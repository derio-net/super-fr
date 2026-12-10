"""`fr.artifacts.view`: the one reader of an artifact that is not the caller's own working
copy (spec 2026-12-03-metadata-off-product-branch R1, R3).

Every repo here is a local sandbox with a bare origin, built by the placement tests' own
fixtures (`Product`, `quiet`, `stealthy`); nothing reaches a network.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts import view as view_mod
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.registry import ARTIFACT_KINDS
from fr.placement.quiet import worktree_path

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_merged import (
    Product,
    _home,
    _row,
    quiet,
    stealthy,
)

__all__ = ["_home", "quiet", "stealthy"]

RUN_TEXT = f"schema_version: {ARTIFACT_KINDS['run'].current_version}\nrun: r-a\n"


def _write(product: Product, name: str, rel: str, text: str) -> Path:
    path = product.feature_root(name) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _drop_fr_worktree(root: Path) -> Path:
    wt = worktree_path(root)
    git(root, "worktree", "remove", "--force", str(wt))
    git(root, "worktree", "prune")
    return wt


def test_a_run_of_another_feature_is_read_at_origin_fr_with_no_worktree(quiet: Product) -> None:
    quiet.feature("a")
    _write(quiet, "a", f"{KIND_DIRS['run']}/r-a.yaml", RUN_TEXT)
    quiet.fr_commit("a", push=True)
    wt = _drop_fr_worktree(quiet.root)
    assert not wt.exists()

    text = view_mod.view_for(quiet.root).show("run", "r-a.yaml", branch="feat/a")

    assert text == RUN_TEXT
    assert not wt.exists()


# --- the three reads, under the three placements (R1) ----------------------------------

JOURNAL_KINDS = tuple(k for k in KIND_DIRS if k.startswith("journal"))
FILE_KINDS = ("run", "run-archived", "spec", "plan", "usage", "acceptance-fragment", *JOURNAL_KINDS)


def _push(product: Product, name: str, files: dict[str, str]) -> None:
    for rel, text in files.items():
        _write(product, name, rel, text)
    product.fr_commit(name, push=True)


@pytest.mark.parametrize("kind", FILE_KINDS)
def test_files_gives_every_file_of_a_kind_for_one_feature_keyed_below_its_directory(
    quiet: Product, kind: str
) -> None:
    quiet.feature("a")
    quiet.feature("b")
    _push(quiet, "a", {f"{KIND_DIRS[kind]}/sub/probe-{kind}.md": f"{kind}\n"})
    _push(quiet, "b", {f"{KIND_DIRS[kind]}/other.md": "b\n"})

    got = view_mod.view_for(quiet.root).files(kind, branch="feat/a")

    assert got[f"sub/probe-{kind}.md"] == f"{kind}\n"
    assert "other.md" not in got


def test_features_lists_every_feature_root_with_the_owner_read_at_the_ref(quiet: Product) -> None:
    quiet.feature("a")
    quiet.feature("b")
    # An unpushed edit of OWNER on disk is not what the ref says.
    (quiet.feature_root("a") / "OWNER").write_text("feat/elsewhere\n")

    got = view_mod.view_for(quiet.root).features()

    assert got == [
        view_mod.FeatureRef("feat__a", "feat/a"),
        view_mod.FeatureRef("feat__b", "feat/b"),
    ]


def test_every_gives_the_files_of_a_kind_per_feature_id(quiet: Product) -> None:
    quiet.feature("a")
    quiet.feature("b")
    quiet.feature("c")
    _push(quiet, "a", {f"{KIND_DIRS['run']}/r-a.yaml": RUN_TEXT})
    _push(quiet, "b", {f"{KIND_DIRS['run']}/r-b.yaml": RUN_TEXT})

    got = view_mod.view_for(quiet.root).every("run")

    assert got == {"feat__a": {"r-a.yaml": RUN_TEXT}, "feat__b": {"r-b.yaml": RUN_TEXT}}


def test_a_snapshot_is_laid_out_as_under_repo_so_the_run_exit_reads_it(
    quiet: Product, tmp_path: Path
) -> None:
    from fr.run.model import RunState, StepRecord
    from fr.verification.exit import run_exit

    spec = f"{KIND_DIRS['spec']}/2026-01-01-alpha.md"
    quiet.feature("a", rows=[_row("alpha-spins")])
    _push(quiet, "a", {spec: "# S\n\n## Verification\n\nstrategy: none\ngate: tester\n"})
    dest = tmp_path / "snap"
    rels = (KIND_DIRS["spec"], KIND_DIRS["acceptance-fragment"])

    out = view_mod.view_for(quiet.root).snapshot(rels, dest, branch="feat/a")

    assert out == dest and (dest / spec).is_file()
    state = RunState(
        run="r",
        workflow="fr-goal@1",
        branch="feat/a",
        started="2026-10-22T00:00:00+00:00",
        cursor="deliver",
        steps={"brainstorm": StepRecord(state="done", emitted={"spec": spec})},
    )
    assert run_exit(dest, state).gates == frozenset({"tester"})


def test_under_repo_every_read_is_the_default_ref_with_no_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    run = root / KIND_DIRS["run"] / "r.yaml"
    run.parent.mkdir(parents=True)
    run.write_text(RUN_TEXT)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "run")
    git(root, "push", "-q", "origin", "main")
    run.write_text("working copy\n")  # never what the view reads

    view = view_mod.view_for(root)

    assert (view.placement, view.ref, view.prefix) == ("repo", "refs/remotes/origin/main", "")
    assert view.show("run", "r.yaml", branch="feat/anything") == RUN_TEXT
    assert view.files("run", branch="feat/anything") == {"r.yaml": RUN_TEXT}
    assert view.features() == [view_mod.FeatureRef("", "main")]
    assert view.every("run") == {"": {"r.yaml": RUN_TEXT}}


def test_under_stealth_the_view_reads_the_tracking_ref(stealthy: Product) -> None:
    from fr.placement import stealth

    stealthy.feature("a")
    _push(stealthy, "a", {f"{KIND_DIRS['run']}/r-a.yaml": RUN_TEXT})
    found = stealth.marker_tracking(stealthy.root)
    assert found is not None
    ref, target = found

    view = view_mod.view_for(stealthy.root)

    assert view.placement == "stealth"
    assert view.ref == stealth._remote_ref(ref)
    assert view.prefix == f"{target}/features"
    assert view.repo == stealth.worktree_path(stealthy.root, ref)
    assert view.show("run", "r-a.yaml", branch="feat/a") == RUN_TEXT
    assert view.files("run", branch="feat/a")["r-a.yaml"] == RUN_TEXT


def test_commit_reads_that_commit_not_the_refs_tip(quiet: Product) -> None:
    quiet.feature("a")
    rel = f"{KIND_DIRS['run']}/r-a.yaml"
    _push(quiet, "a", {rel: RUN_TEXT + "# first\n"})
    first = git(quiet.root, "rev-parse", "refs/remotes/origin/fr").strip()
    _push(quiet, "a", {rel: RUN_TEXT + "# second\n"})
    view = view_mod.view_for(quiet.root)

    assert view.show("run", "r-a.yaml", branch="feat/a") == RUN_TEXT + "# second\n"
    assert view.show("run", "r-a.yaml", branch="feat/a", commit=first) == RUN_TEXT + "# first\n"
    assert view.files("run", branch="feat/a", commit=first) == {"r-a.yaml": RUN_TEXT + "# first\n"}
    assert view.every("run", commit=first) == {"feat__a": {"r-a.yaml": RUN_TEXT + "# first\n"}}


# --- a reader that cannot reach its artifacts refuses (R3) -----------------------------

READS = {
    "show": lambda v, tmp: v.show("run", "r-a.yaml", branch="feat/a"),
    "files": lambda v, tmp: v.files("run", branch="feat/a"),
    "features": lambda v, tmp: v.features(),
    "every": lambda v, tmp: v.every("run"),
    "snapshot": lambda v, tmp: v.snapshot((KIND_DIRS["run"],), tmp / "snap", branch="feat/a"),
}


@pytest.mark.parametrize("read", sorted(READS))
def test_every_read_refuses_when_the_ref_is_not_fetched(
    quiet: Product, tmp_path: Path, read: str
) -> None:
    quiet.feature("a")
    git(quiet.root, "update-ref", "-d", "refs/remotes/origin/fr")

    with pytest.raises(view_mod.ViewUnreachable) as caught:
        READS[read](view_mod.view_for(quiet.root), tmp_path)

    message = str(caught.value)
    assert "quiet" in message
    assert "refs/remotes/origin/fr" in message
    assert "git fetch origin fr" in message


def test_a_feature_the_ref_does_not_hold_is_an_answer_never_the_error(quiet: Product) -> None:
    quiet.feature("a")
    view = view_mod.view_for(quiet.root)

    assert view.show("run", "r-a.yaml", branch="feat/nobody") is None
    assert view.files("run", branch="feat/nobody") == {}


def test_a_git_failure_other_than_a_missing_ref_refuses_too(quiet: Product) -> None:
    from dataclasses import replace

    quiet.feature("a")
    view = view_mod.view_for(quiet.root)
    broken = replace(view, repo=quiet.root.parent / "no-such-repo")
    broken.repo.mkdir()

    with pytest.raises(view_mod.ViewUnreachable):
        broken.files("run", branch="feat/a", commit="0" * 40)


@pytest.mark.parametrize("where", ["gone", "not-a-repo"])
def test_a_git_that_cannot_read_the_repo_is_named_not_read_as_an_unfetched_ref(
    quiet: Product, where: str
) -> None:
    """l-errors-r12: `_tip`/`_commit` swallowed git's own error, so a missing stealth clone
    or a git that could not run read as "the ref names no commit here, fetch it"."""
    from dataclasses import replace

    quiet.feature("a")
    view = view_mod.view_for(quiet.root)
    broken = replace(view, repo=quiet.root.parent / f"no-such-repo-{where}")
    if where == "not-a-repo":
        broken.repo.mkdir()
    with pytest.raises(view_mod.ViewUnreachable) as caught:
        broken.tip()
    assert "names no commit" not in str(caught.value)
    with pytest.raises(view_mod.ViewUnreachable) as caught:
        broken.files("run", branch="feat/a", commit="0" * 40)
    assert "is not a commit this repository has" not in str(caught.value)


def test_the_refusal_is_a_settings_error(quiet: Product) -> None:
    from fr.settings import SettingsError

    assert issubclass(view_mod.ViewUnreachable, SettingsError)


def test_the_view_imports_no_cli_console_commands_or_triage() -> None:
    import ast

    tree = ast.parse(Path(view_mod.__file__).read_text())
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    banned = ("typer", "rich", "fr.commands", "fr.triage")
    assert not [m for m in names if m.startswith(banned)]


# --- review fixes (p1-r1, p1-r2) ---------------------------------------------------------

UNKNOWN = "1" * 40


def test_a_commit_git_lacks_is_refused_by_show_and_features(quiet: Product) -> None:
    quiet.feature("a")
    view = view_mod.view_for(quiet.root)

    with pytest.raises(view_mod.ViewUnreachable, match=UNKNOWN[:12]):
        view.show("run", "r-a.yaml", branch="feat/a", commit=UNKNOWN)
    with pytest.raises(view_mod.ViewUnreachable, match=UNKNOWN[:12]):
        view.features(commit=UNKNOWN)


def test_under_repo_a_commit_git_lacks_is_refused_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    view = view_mod.view_for(root)

    with pytest.raises(view_mod.ViewUnreachable):
        view.show("run", "r.yaml", branch="main", commit=UNKNOWN)
    with pytest.raises(view_mod.ViewUnreachable):
        view.features(commit=UNKNOWN)


def test_a_missing_path_with_a_space_is_absent_not_a_crash(quiet: Product) -> None:
    quiet.feature("a")
    _push(quiet, "a", {f"{KIND_DIRS['run']}/has space.yaml": "spaced\n"})
    view = view_mod.view_for(quiet.root)

    assert view.show("run", "absent one.yaml", branch="feat/a") is None
    assert view.show("run", "has space.yaml", branch="feat/a") == "spaced\n"


def test_the_ops_artifact_checkout_turns_a_git_failure_of_show_into_git_error(
    tmp_path: Path,
) -> None:
    """p1-r4: `_at_pin` and `record_pin` catch `GitError` to give the exit-2 refusal; the
    view's refusal must not escape them from `show` (as `list_files` already converts)."""
    from fr.ops.placement import ArtifactCheckout
    from fr.triage.gitseam import GitError

    not_a_repo = tmp_path / "plain"
    not_a_repo.mkdir()
    co = ArtifactCheckout(not_a_repo, "features/feat__a")

    with pytest.raises(GitError):
        co.show("HEAD", "features/feat__a/OWNER")
    with pytest.raises(GitError):
        co.list_files("HEAD", "features")


def test_files_below_reads_only_that_folder_of_the_kind(quiet: Product) -> None:
    """p2-r9: a reader of one plan folder reads one plan, not every plan of the feature."""
    quiet.feature("a")
    _push(
        quiet,
        "a",
        {f"{KIND_DIRS['plan']}/p1/01.yaml": "1\n", f"{KIND_DIRS['plan']}/p2/01.yaml": "2\n"},
    )

    view = view_mod.view_for(quiet.root)

    assert view.files("plan", branch="feat/a", below="p1") == {"p1/01.yaml": "1\n"}
    assert set(view.files("plan", branch="feat/a")) == {"p1/01.yaml", "p2/01.yaml"}
    with pytest.raises(view_mod.ViewUnreachable):
        view.files("plan", branch="feat/a", below="../run")


def _crafted_commit(root: Path, *entries: tuple[str, str]) -> str:
    """A commit whose root tree holds *entries* (name, blob text) with names `git add`
    would refuse (`..`, `.git`), built with `hash-object --literally` as a hostile remote could."""
    import subprocess

    def run(*args: str, data: bytes | None = None) -> str:
        done = subprocess.run(["git", *args], cwd=root, input=data, capture_output=True, check=True)
        return done.stdout.decode().strip()

    body = b""
    for name, text in entries:
        blob = run("hash-object", "-w", "--stdin", data=text.encode())
        body += b"100644 " + name.encode() + b"\0" + bytes.fromhex(blob)
    tree = run("hash-object", "-t", "tree", "-w", "--stdin", "--literally", data=body)
    return run(
        "-c", "user.name=t", "-c", "user.email=t@example.com", "commit-tree", tree, "-m", "x"
    )


@pytest.mark.parametrize("name", ["..", ".git", ".GIT", "."])
def test_p3_r1_a_tree_path_that_leaves_the_root_or_plants_dot_git_is_refused(
    quiet: Product, name: str
) -> None:
    commit = _crafted_commit(quiet.root, (name, "owned"), ("ok.txt", "fine"))
    with pytest.raises(view_mod.ViewUnreachable, match="refusing to read"):
        view_mod._ls(quiet.root, commit, "")


# --- a read across features migrates in memory, never the frozen root (R27) ------------

OLD_PLAN = "slug: demo\nfr_version: '>=1.0.0,<2.0.0'\nschema_version: 2\n"
NEW_RUN = "schema_version: 9999\nrun: r-new\n"


def test_every_returns_an_older_features_file_migrated_and_leaves_the_ref_alone(
    quiet: Product,
) -> None:
    quiet.feature("a")
    rel = f"{KIND_DIRS['plan']}/demo/_meta.yaml"
    _push(quiet, "a", {rel: OLD_PLAN})
    view = view_mod.view_for(quiet.root)

    got = view.every("plan")["feat__a"]["demo/_meta.yaml"]

    assert got != OLD_PLAN and "<2.0.0" not in got  # the registered repair widened the ceiling
    assert view.show("plan", "demo/_meta.yaml", branch="feat/a") == OLD_PLAN  # byte-identical


def test_a_root_with_a_newer_stamp_is_named_while_the_others_are_returned(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    """p7-r2: a newer-stamped file is a per-file problem: named (root, file, "upgrade"),
    never passed to a closed-world parser, and the other roots are still read."""
    quiet.feature("a")
    quiet.feature("b")
    _push(quiet, "a", {f"{KIND_DIRS['run']}/r-a.yaml": RUN_TEXT})
    _push(quiet, "b", {f"{KIND_DIRS['run']}/r-new.yaml": NEW_RUN})
    view = view_mod.view_for(quiet.root)

    problems: list[view_mod.FileProblem] = []
    got = view.every("run", problems=problems)

    assert got == {"feat__a": {"r-a.yaml": RUN_TEXT}}
    assert [(p.feature, p.key) for p in problems] == [("feat__b", "r-new.yaml")]
    assert "newer fr" in problems[0].why and "upgrade" in problems[0].why
    with pytest.raises(view_mod.ViewFileError, match=r"feat__b.*newer fr.*upgrade"):
        view.every("run")
    assert view.readable("run") == {"feat__a": {"r-a.yaml": RUN_TEXT}}
    err = capsys.readouterr().err
    assert "r-new.yaml" in err and "feat__b" in err and "upgrade" in err


# --- p7-sec-1: one feature's bad file never aborts the read for every feature --------------

BAD_RUN = f"schema_version: {ARTIFACT_KINDS['run'].current_version - 1}\nrun: [unterminated\n"


def _two_features_one_bad(quiet: Product) -> view_mod.ArtifactView:
    quiet.feature("a")
    quiet.feature("b")
    _push(quiet, "a", {f"{KIND_DIRS['run']}/r-a.yaml": RUN_TEXT})
    _push(quiet, "b", {f"{KIND_DIRS['run']}/r-bad.yaml": BAD_RUN})
    return view_mod.view_for(quiet.root)


def test_a_bad_file_fails_a_gating_read_naming_the_feature_and_the_file(quiet: Product) -> None:
    view = _two_features_one_bad(quiet)

    with pytest.raises(view_mod.ViewFileError) as err:
        view.every("run")

    assert "feat__b" in str(err.value) and "r-bad.yaml" in str(err.value)


def test_an_informational_read_skips_the_bad_file_and_reports_it(quiet: Product) -> None:
    view = _two_features_one_bad(quiet)
    problems: list[view_mod.FileProblem] = []

    got = view.every("run", problems=problems)

    assert got == {"feat__a": {"r-a.yaml": RUN_TEXT}}  # the good feature is still read
    assert [(p.feature, p.key) for p in problems] == [("feat__b", "r-bad.yaml")]
    assert "feat__b" in problems[0].line() and "r-bad.yaml" in problems[0].line()


def test_own_problems_fails_only_on_the_gated_features_own_file(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    """p7-r1: a reader gating feature A is not failed by feature B's bad file."""
    view = _two_features_one_bad(quiet)
    problems: list[view_mod.FileProblem] = []
    view.every("run", problems=problems)

    view_mod.own_problems(problems, ["feat__a"])  # B's file: named, not fatal
    assert "r-bad.yaml" in capsys.readouterr().err
    with pytest.raises(view_mod.ViewFileError, match="feat__b"):
        view_mod.own_problems(problems, ["feat__b"])


LENS_JOURNAL = (
    "<!-- fr:journal-schema=3 -->\n# Journal: p\n\n"
    "<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-01-01T00:00:00 "
    "lens=security step=implement-phase -->\n### lens-security-1 · lens · why\n"
)


def test_debt_names_a_bad_journal_of_one_feature_and_still_reads_the_others(
    quiet: Product,
) -> None:
    """An informational reader (`fr debt`) skips the file and says so (p7-sec-1)."""
    from fr.debt import engine

    quiet.feature("a")
    quiet.feature("b")
    good = (
        "<!-- fr:journal-schema=5 -->\n# Journal: p\n\n"
        "<!-- fr:journal kind=discovery scope=plan id=d1 created=2026-01-01T00:00:00 -->\n"
        "### d1 · discovery · t\n\nbody\n"
    )
    _push(quiet, "a", {f"{KIND_DIRS['journal-plans']}/p.md": good})
    _push(quiet, "b", {f"{KIND_DIRS['journal-plans']}/q.md": LENS_JOURNAL})

    read = engine.read_journals(quiet.root)

    assert any("feat__b" in line and "q.md" in line for line in read.unreadable), (
        read.unreadable,
        list(read.entries),
    )
    assert any("p.md" in str(path) for path in read.entries)
