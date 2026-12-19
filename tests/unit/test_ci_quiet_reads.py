"""CI's fr commands read a quiet repo from fetched refs on a detached checkout, with no
worktree (spec 2026-12-03-metadata-off-product-branch R24).

A forge's checkout action leaves a detached HEAD, an empty HOME and no `fr` worktree. The
commands CI runs must answer there as they do in a workspace of the same repo, create no
worktree, and refuse (naming the ref and the fetch) when `origin/fr` or `origin/fr-config`
was not fetched. Every repo is a local sandbox with a bare origin.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.clean_product import to_clean
from tests.unit.placement_product import ROW, Product, _home, _row, quiet
from tests.unit.settings_repo import git

__all__ = ["_home", "quiet"]


@pytest.fixture
def ci(quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    """(workspace, ci checkout, ci home): a fresh clone with full history at a detached
    commit, an empty HOME, `CI=true`."""
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    to_clean(quiet)
    git(quiet.root, "checkout", "-q", "feat/a")  # the workspace of the merged feature
    workspace = quiet.root
    origin = git(workspace, "remote", "get-url", "origin").strip()
    clone = tmp_path / "ci" / "widgets"
    clone.parent.mkdir()
    git(clone.parent, "clone", "-q", origin, str(clone))
    git(clone, "config", "user.name", "t")
    git(clone, "config", "user.email", "t@example.invalid")
    git(clone, "checkout", "-q", "--detach", "origin/main")
    home = tmp_path / "ci-home"
    home.mkdir()
    return workspace, clone, home


def _run(cwd: Path, home: Path | None, argv: list[str]) -> tuple[int, str]:
    env: dict[str, str | None] = {**os.environ, "FR_REPO_ROOT": str(cwd)}
    if home is not None:
        # The CI checkout runs with the CLI-entry migration gate LIVE (review p7-r1): it
        # resolves the artifact space before any command, and must not refuse a detached
        # checkout. (The suite's autouse skip hides it; the workspace is the baseline.)
        env["FR_SKIP_MIGRATION"] = None
        env.update({"HOME": str(home), "CI": "true"})
    runner = CliRunner()
    prev = Path.cwd()
    os.chdir(cwd)
    try:
        result = runner.invoke(app, argv, env=env)
    finally:
        os.chdir(prev)
    out = result.output
    if result.exception is not None and not isinstance(result.exception, SystemExit):
        import traceback

        out += "".join(traceback.format_exception(result.exception))
    return result.exit_code, out


def _norm(out: str, *roots: Path) -> str:
    """*out* with every root, and every other absolute path, made one token: where a
    command printed its files is not what is compared."""
    for root in roots:
        for spelling in {str(root), str(root.resolve())}:
            out = out.replace(spelling, "<root>")
    out = re.sub(r"(?<![\w.~<>-])/[^\s\"'`)\]:,]+", "<path>", out)
    out = re.sub(r"<root>(?:/[^\s\"'`)\]:,]*)?", "<path>", out)
    out = re.sub(r'"generated_at": "[^"]*"', '"generated_at": "<time>"', out)
    # The old switch's copy (`settings.yaml` at the `fr` branch's root, read before fr 9.2)
    # is validated where a worktree holds it; a checkout with none counts one artifact less.
    out = re.sub(r"of \d+ artifact\(s\)", "of N artifact(s)", out)
    return re.sub(r"\d+ artifact\(s\) checked", "N artifact(s) checked", out).strip()


def _commands(sha: str, facts: Path) -> list[list[str]]:
    return [
        ["validate", "artifacts"],  # strict, the default everywhere (p7-r3)
        ["validate", "artifacts", "--allow-migratable"],
        ["acceptance", "check"],
        ["acceptance", "summary"],
        ["acceptance", "report", "--link-mode", "github", "--ref", sha],
        ["acceptance", "pages-check"],
        ["docs", "check"],
        ["release", "status", "--from-json", str(facts), "--json"],
        ["debt", "--json", "--offline"],
        ["debt", "issue"],  # CI also runs it with --yes, which writes to the forge
    ]


def _argv_id(argv: list[str]) -> str:
    return " ".join(argv[:3])


@pytest.fixture
def facts(tmp_path: Path) -> Path:
    path = tmp_path / "facts.json"
    path.write_text(json.dumps({"prs": [], "tags": [], "hold": None}))
    return path


@pytest.mark.parametrize("index", range(10), ids=lambda i: str(i))
def test_each_ci_command_answers_as_in_a_workspace_with_no_worktree(
    ci: tuple[Path, Path, Path], facts: Path, index: int
) -> None:
    workspace, clone, home = ci
    sha = git(clone, "rev-parse", "HEAD").strip()
    argv = _commands(sha, facts)[index]
    want_code, want_out = _run(workspace, None, argv)
    got_code, got_out = _run(clone, home, argv)
    assert got_code == want_code, (argv, got_out)
    assert _norm(got_out, clone, home) == _norm(want_out, workspace, home), argv
    assert not (home / ".cache/fr/worktrees").exists(), "CI made a worktree"
    assert len(git(clone, "worktree", "list").splitlines()) == 1, "CI left a linked worktree"


ARTIFACT_READERS = (0, 1, 2, 3, 4, 8)
"""The `_commands` that read fr's artifacts (the others read settings or the forge alone)."""


@pytest.mark.parametrize("index", ARTIFACT_READERS, ids=lambda i: str(i))
def test_an_unfetched_artifact_branch_refuses_naming_the_ref_and_the_fetch(
    ci: tuple[Path, Path, Path], facts: Path, index: int
) -> None:
    """The branch is gone from the checkout's refs: the answer is a refusal, never "no
    artifacts" (R3). A missing `origin/fr-config` is tested below, on the post-9.2 shape: before
    fr 9.2 the old switch copy on `origin/fr` still names quiet."""
    _, clone, home = ci
    git(clone, "update-ref", "-d", "refs/remotes/origin/fr")
    sha = git(clone, "rev-parse", "HEAD").strip()
    code, out = _run(clone, home, _commands(sha, facts)[index])
    assert code == 2, out
    flat = " ".join(out.split())
    assert "origin/fr" in flat and "git fetch origin fr" in flat, out
    assert not (home / ".cache/fr/worktrees").exists()


def _debt_origin(clone: Path, slug: str) -> None:
    # A local path alone is refused before the matrix guard. Keep every fetch local.
    bare = git(clone, "remote", "get-url", "origin").strip()
    url = f"https://github.com/{slug}.git"
    git(clone, "config", f"url.{bare}.insteadOf", url)
    git(clone, "config", "remote.origin.url", url)


@pytest.mark.parametrize("case", ["mismatch", "invalid-bytes"])
def test_debt_identity_checks_an_existing_branch_without_a_worktree(
    ci: tuple[Path, Path, Path], quiet: Product, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    from fr.archive_followups import owed_identity

    from tests.unit.placement_product import REPO

    _, clone, home = ci
    quiet.feature("b")
    fragment = quiet.write_fragment("b")
    if case == "invalid-bytes":
        fragment.write_bytes(b"repo: bad/\xff\n")
    else:
        fragment.write_text(fragment.read_text().replace(REPO, "other/widgets"))
    quiet.fr_commit("b")
    git(clone, "fetch", "-q", "origin")
    git(clone, "checkout", "-q", "feat/b")
    _debt_origin(clone, REPO)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CI", raising=False)

    slug, why = owed_identity(clone)

    assert slug is None, why
    if case == "invalid-bytes":
        assert "acceptance.yaml" in why and "UTF-8" in why, why
    else:
        assert "fragments name other/widgets" in why, why
    assert not (home / ".cache/fr/worktrees").exists()


@pytest.mark.parametrize(
    "case", ["match", "mismatch", "stale", "no-default", "unreadable", "disputed", "dropped"]
)
def test_debt_issue_preview_checks_the_merged_identity_without_a_feature(
    ci: tuple[Path, Path, Path], quiet: Product, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    from fr.commands import debt_cmd

    from tests.unit.fakes import FakeGhClient
    from tests.unit.placement_product import REPO

    _, clone, home = ci
    if case in ("unreadable", "disputed"):
        quiet.feature("b")
        (quiet.feature_root("b") / "acceptance.yaml").write_text("repo: [\n")
        quiet.fr_commit("b")
        quiet.merge("b")
        if case == "disputed":
            directory = quiet.feature_root("b")
            (directory / "feature.yaml").write_text("fr_schema: [\n")
            quiet.wt_commit(directory, "break metadata after merge")
        git(clone, "fetch", "-q", "origin")
    elif case == "stale":
        # The placement ref already holds a; only the debt fetch learns it merged.
        git(clone, "update-ref", "refs/remotes/origin/main", "origin/main~1")
    elif case == "no-default":
        git(clone, "update-ref", "-d", "refs/remotes/origin/main")
        git(clone, "config", "remote.origin.fetch", "+refs/heads/fr:refs/remotes/origin/fr")
    elif case == "dropped":
        from tests.unit.test_ops_gap_quiet_fold import _drop_feature

        _drop_feature(monkeypatch, "a")

    slug = "other/widgets" if case in ("mismatch", "stale") else REPO
    _debt_origin(clone, slug)
    forge = FakeGhClient()
    monkeypatch.setattr(debt_cmd, "_client", lambda root: forge)

    code, out = _run(clone, home, ["debt", "issue"])

    assert not (home / ".cache/fr/worktrees").exists()
    if case == "match":
        assert code == 0 and "preview" in out and ROW in out, out
        assert [args["repo"] for op, args in forge.calls if op == "list_open_issues_with_body"] == [
            REPO
        ]
    else:
        assert code == 1 and not forge.calls, out
        if case in ("mismatch", "stale"):
            assert f"fragments name {REPO} but the origin remote is {slug}" in out
        else:
            assert "cannot verify the acceptance" in out


@pytest.mark.parametrize("case", ["invalid-origin", "issues-off"])
def test_debt_issue_guards_run_before_fetch(
    ci: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    from fr import archive, settings

    from tests.unit.placement_product import REPO

    _, clone, home = ci
    if case == "issues-off":
        _debt_origin(clone, REPO)
        monkeypatch.setattr(settings, "forge_block", lambda root, kind: "issues off")
    monkeypatch.setattr(archive, "_fetch", lambda *args: pytest.fail("unexpected fetch"))

    code, out = _run(clone, home, ["debt", "issue"])

    if case == "issues-off":
        assert code == 0 and "skipped" in out, out
    else:
        assert code == 1 and "does not name an owner/repo" in out, out


def test_debt_issue_honours_a_fetched_issue_refusal(
    ci: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import debt_cmd

    from tests.unit.placement_product import REPO

    workspace, clone, home = ci
    _debt_origin(clone, REPO)
    git(workspace, "checkout", "-q", "--detach", "origin/fr-config")
    settings = workspace / ".fr/settings.yaml"
    settings.write_text(settings.read_text() + "  issues: off\n")
    git(workspace, "commit", "-qam", "disable issues")
    git(workspace, "push", "-q", "origin", "HEAD:fr-config")
    monkeypatch.setattr(debt_cmd, "_client", lambda root: pytest.fail("unexpected issue lookup"))

    code, out = _run(clone, home, ["debt", "issue"])

    assert code == 0 and "skipped" in out and "forge.issues: off" in out, out


def test_debt_identity_never_asks_the_forge_for_ledger_labels(
    ci: tuple[Path, Path, Path], quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement import merged

    from tests.unit.placement_product import _amend, _gated, _ledger_write

    _, clone, home = ci
    quiet.feature("b", rows=[_gated("beta-spins")])
    quiet.merge("b")
    _ledger_write(quiet, "b", [_amend("beta-spins", 0, "ci")])
    git(clone, "fetch", "-q", "origin")
    _debt_origin(clone, "other/widgets")
    monkeypatch.setattr(merged, "forge_for", lambda root: pytest.fail("unexpected PR lookup"))

    code, out = _run(clone, home, ["debt", "issue"])

    assert code == 1 and "but the origin remote is other/widgets" in out, out


def test_the_archive_sweep_is_a_no_op_on_a_quiet_ci_checkout(
    ci: tuple[Path, Path, Path],
) -> None:
    _, clone, home = ci
    before = git(clone, "for-each-ref").strip()
    code, out = _run(clone, home, ["debt", "archive-pr", "--yes"])
    assert code == 0, out
    assert "skipped: nothing to archive" in out
    assert git(clone, "for-each-ref").strip() == before  # no branch, no push
    assert not (home / ".cache/fr/worktrees").exists()


def test_the_layout_guard_copies_nothing_in_a_workspace_and_reads_a_detached_checkout(
    ci: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """`require_migrated_layout` runs before `fr status`, `plan`, `pickup` and `apply`: the
    placement branch has no archive to move, so it copies nothing anywhere. The commands behind
    it are served a copy only on a detached checkout with no `fr` worktree (CI; review p7-r7)."""
    from fr.artifacts import paths
    from fr.commands.common import require_migrated_layout
    from fr.placement import unconverted

    workspace, clone, home = ci
    copies: list[Path] = []
    real = unconverted._copy
    monkeypatch.setattr(
        unconverted, "_copy", lambda repo, *a: copies.append(Path(repo)) or real(repo, *a)
    )
    require_migrated_layout(workspace)
    assert paths.read_space(workspace).root == paths.space_for(workspace, create=False).root
    assert copies == [], "a workspace's read copied origin/fr"
    monkeypatch.setenv("HOME", str(home))
    require_migrated_layout(clone)
    assert copies == []
    assert paths.is_snapshot(paths.read_space(clone))
    assert [p.resolve() for p in copies] == [clone.resolve()]
    assert len(git(clone, "worktree", "list").splitlines()) == 1


def test_an_in_flight_feature_with_a_test_plan_does_not_fail_every_other_pr(
    ci: tuple[Path, Path, Path], quiet: Product
) -> None:
    """The staleness guard judges the merged features' specs against the fold, and the
    branch's own; an unmerged feature on `origin/fr` has rows nobody folded yet (review
    p7-r2)."""
    _, clone, home = ci
    quiet.feature("b")
    spec = quiet.feature_root("b") / "spec.md"
    spec.write_text("# b\n\n## Test Plan\n\n1. [unit] b works\n")
    git(quiet.root, "checkout", "-q", "feat/a")
    quiet.fr_commit("b", "chore(fr): b's spec")
    git(clone, "fetch", "-q", "origin")
    code, out = _run(clone, home, ["acceptance", "check"])
    assert "staleness" not in out, out
    assert "-b" not in out.replace("<root>", ""), out


def _post_9_2_shape(clone: Path, *, config_fetched: bool) -> None:
    """The CI clone as a repo made after fr 9.2 leaves it: `origin/fr` holds features and
    ledger only (no root `settings.yaml`), the switch lives on `origin/fr-config`."""
    tree = git(clone, "ls-tree", "origin/fr")
    keep = "".join(
        line + "\n" for line in tree.splitlines() if not line.endswith("\tsettings.yaml")
    )
    new_tree = subprocess.run(
        ["git", "mktree"], cwd=clone, input=keep, capture_output=True, text=True, check=True
    ).stdout.strip()
    commit = git(clone, "commit-tree", new_tree, "-m", "post 9.2 fr branch").strip()
    git(clone, "update-ref", "refs/remotes/origin/fr", commit)
    if not config_fetched:
        git(clone, "update-ref", "-d", "refs/remotes/origin/fr-config")


@pytest.mark.parametrize("index", ARTIFACT_READERS, ids=lambda i: str(i))
def test_an_unfetched_configuration_branch_refuses_naming_the_ref_and_the_fetch(
    ci: tuple[Path, Path, Path], facts: Path, index: int
) -> None:
    """A repo made after fr 9.2 names quiet only on `origin/fr-config`. With that branch
    missing from the fetch, the checkout would read as `repo` and every artifact reader
    would find nothing: it refuses instead (review p7-r3)."""
    _, clone, home = ci
    _post_9_2_shape(clone, config_fetched=False)
    sha = git(clone, "rev-parse", "HEAD").strip()
    code, out = _run(clone, home, _commands(sha, facts)[index])
    assert code == 2, out
    flat = " ".join(out.split())
    assert "origin/fr-config" in flat and "git fetch origin fr-config" in flat, out


def test_a_fetched_configuration_branch_reads_the_post_9_2_shape_as_quiet(
    ci: tuple[Path, Path, Path], facts: Path
) -> None:
    _, clone, home = ci
    _post_9_2_shape(clone, config_fetched=True)
    sha = git(clone, "rev-parse", "HEAD").strip()
    code, out = _run(clone, home, _commands(sha, facts)[2])
    assert "git fetch origin" not in out, out
    assert "alpha-spins" in out, out  # the merged feature's row is read from origin/fr


def test_a_refusal_where_the_worktree_is_here_is_raised_not_read_as_a_snapshot(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r9: `read_space` swallowed every refusal of `space_for`, R23's sticky one
    among them, and read the `origin/fr` snapshot in silence. Only a missing worktree (a CI
    checkout) falls through; a refusal where the `fr` worktree is here is raised."""
    from fr.artifacts import paths
    from fr.settings import SettingsError

    quiet.feature("a", rows=[_row(ROW)])
    to_clean(quiet)
    git(quiet.root, "checkout", "-q", "feat/a")
    assert paths.read_space(quiet.root).feature == quiet.feature_id("a")  # type: ignore[attr-defined]  # the live space, as before

    def sticky(root: Path, *, create: bool = True) -> paths.ArtifactSpace:
        raise paths.sticky_refusal("repo", "quiet", str(root / ".fr-isolation"))

    monkeypatch.setattr(paths, "space_for", sticky)
    with pytest.raises(SettingsError, match="repo"):
        paths.read_space(quiet.root)


def test_an_unreadable_origin_fr_tree_refuses_rather_than_reading_no_artifacts(
    ci: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r11: a failed `ls-tree` of origin/fr read as "holds no artifacts", so the
    checkout read as `repo` with nothing in it."""
    import fr.placement.quiet as quiet_mod

    _, clone, _home = ci
    _post_9_2_shape(clone, config_fetched=False)
    real = quiet_mod._git

    def failing(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
        if args[:1] == ("ls-tree",):
            return subprocess.CompletedProcess(["git", *args], 128, "", "fatal: bad object")
        return real(root, *args)

    monkeypatch.setattr(quiet_mod, "_git", failing)
    problem = quiet_mod.unfetched_configuration(clone)
    assert problem is not None and "bad object" in str(problem)


def _pr_event(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clone: Path,
    home: Path,
    branch: str,
    *,
    fork: str | None = None,
    login: str | None = "someone",
) -> None:
    """The environment of an Actions `pull_request` run on *clone*: its event file names *branch*
    as the head, in the base repository or, with *fork*, in that owner's fork."""
    base = {"full_name": "acme/widgets"}
    head_repo = {"full_name": f"{fork}/widgets"} if fork else base
    head: dict[str, object] = {"ref": branch, "repo": head_repo}
    if login is not None:
        head["user"] = {"login": fork or "acme"}
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"head": head, "base": {"repo": base}}}))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_HEAD_REF", branch)
    monkeypatch.setenv("GITHUB_WORKSPACE", str(clone))


def _in_flight_amendment(quiet: Product, clone: Path) -> None:
    """Feature b, not merged, amends the merged row ROW in its own fragment (#2042)."""
    from tests.unit.placement_product import _amend

    quiet.feature("b", amendments=[_amend(ROW, 0, "unwired")])
    git(quiet.root, "checkout", "-q", "feat/a")
    git(clone, "fetch", "-q", "origin")


def test_a_pull_requests_ci_folds_its_own_unmerged_feature(
    ci: tuple[Path, Path, Path], quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2042: on a detached CI checkout the snapshot of origin/fr had no feature of its own, so
    a PR's own amendments were never folded and CI judged the rows as merged alone."""
    from fr.acceptance.fold import clear_fold_cache, effective
    from fr.artifacts import paths

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    _pr_event(tmp_path, monkeypatch, clone, home, "feat/b")
    clear_fold_cache()
    space = paths.read_space(clone)
    assert paths.is_snapshot(space)
    assert space.feature == quiet.feature_id("b")  # type: ignore[attr-defined]
    rows = {r.id: r for r in effective(clone).matrix.rows}
    assert rows[ROW].status == "unwired"
    code, out = _run(clone, home, ["acceptance", "check"])  # the CI job's gate
    assert code == 0 and "{'unwired': 1}" in out, out
    code, out = _run(clone, home, ["acceptance", "summary"])
    assert code == 0 and "<code>alpha-spins</code> [unwired]" in out, out


def test_a_ci_run_that_is_no_pull_request_folds_merged_features_alone(
    ci: tuple[Path, Path, Path], quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.acceptance.fold import clear_fold_cache, effective
    from fr.artifacts import paths

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("CI", "true")
    for name in ("GITHUB_EVENT_PATH", "GITHUB_HEAD_REF", "GITHUB_WORKSPACE"):
        monkeypatch.delenv(name, raising=False)
    clear_fold_cache()
    assert paths.read_space(clone).feature is None  # type: ignore[attr-defined]
    rows = {r.id: r for r in effective(clone).matrix.rows}
    assert rows[ROW].status == "not-implemented"


def test_a_fork_pr_with_the_same_branch_name_is_not_given_that_feature(
    ci: tuple[Path, Path, Path], quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fork's `feat/b` is not this repo's `feat/b`: its own amendments are not folded."""
    from fr.acceptance.fold import clear_fold_cache, effective
    from fr.artifacts import paths

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    _pr_event(tmp_path, monkeypatch, clone, home, "feat/b", fork="mallory")
    clear_fold_cache()
    assert paths.read_space(clone).feature != quiet.feature_id("b")  # type: ignore[attr-defined]
    rows = {r.id: r for r in effective(clone).matrix.rows}
    assert rows[ROW].status == "not-implemented"


def test_a_pr_whose_head_cannot_be_told_refuses_rather_than_folding_merged_alone(
    ci: tuple[Path, Path, Path], quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fail closed (#2042): a pull_request event whose fork owner cannot be read names no
    feature, and the reader says so instead of reading the merged features as the PR's view."""
    from fr.artifacts import paths
    from fr.settings import SettingsError

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    _pr_event(tmp_path, monkeypatch, clone, home, "feat/b", fork="mallory", login=None)
    with pytest.raises(SettingsError, match="head"):
        paths.read_space(clone)


def test_a_pr_whose_branch_has_no_feature_yet_reads_the_merged_rows_and_passes(
    ci: tuple[Path, Path, Path], quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The common case (review d-r1): a PR that never wrote an artifact. No `feature.yaml`
    names its branch, so the snapshot has no feature of its own (none is minted, review of
    #2051), and the CI job's commands answer as they do for a run that is no pull request's."""
    from fr.acceptance.fold import clear_fold_cache, effective
    from fr.artifacts import paths

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    _pr_event(tmp_path, monkeypatch, clone, home, "fix/no-artifacts")
    clear_fold_cache()
    assert paths.read_space(clone).feature is None  # type: ignore[attr-defined]
    rows = {r.id: r for r in effective(clone).matrix.rows}
    assert rows[ROW].status == "not-implemented"
    code, out = _run(clone, home, ["acceptance", "check"])
    assert code == 0 and "{'not-implemented': 1}" in out, out
    code, out = _run(clone, home, ["acceptance", "summary"])
    assert code == 0 and "<code>alpha-spins</code> [not-implemented]" in out, out


@pytest.mark.parametrize("case", ["push-event", "another-workspace"])
def test_a_push_event_or_another_checkouts_event_names_no_feature(
    ci: tuple[Path, Path, Path],
    quiet: Product,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    """Review d-r1: only a pull_request event of THIS checkout names its feature. A push's event
    file (no `pull_request`) and an event for the checkout at another GITHUB_WORKSPACE leave the
    snapshot with none, so the fold is the merged features' alone, as before #2042."""
    from fr.acceptance.fold import clear_fold_cache, effective
    from fr.artifacts import paths

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    _pr_event(tmp_path, monkeypatch, clone, home, "feat/b")
    if case == "push-event":
        (tmp_path / "event.json").write_text(json.dumps({"ref": "refs/heads/main"}))
        monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
        monkeypatch.delenv("GITHUB_HEAD_REF")
    else:
        other = tmp_path / "elsewhere"
        other.mkdir()
        monkeypatch.setenv("GITHUB_WORKSPACE", str(other))
    clear_fold_cache()
    assert paths.read_space(clone).feature is None  # type: ignore[attr-defined]
    rows = {r.id: r for r in effective(clone).matrix.rows}
    assert rows[ROW].status == "not-implemented"


@pytest.mark.parametrize("branch", ["___", "fix/___"])
def test_a_pr_whose_branch_has_no_feature_and_no_name_left_folds_merged_alone(
    ci: tuple[Path, Path, Path],
    quiet: Product,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    branch: str,
) -> None:
    """Review of #2051: CI mints no feature id for a head branch that names none, since a name
    fr cannot make from the branch (`choose_name`'s NamingError) would fail a PR that wrote no
    artifact. Such a PR reads the merged features alone, as before #2042."""
    from fr.acceptance.fold import clear_fold_cache, effective
    from fr.artifacts import paths

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    _pr_event(tmp_path, monkeypatch, clone, home, branch)
    clear_fold_cache()
    assert paths.read_space(clone).feature is None  # type: ignore[attr-defined]
    rows = {r.id: r for r in effective(clone).matrix.rows}
    assert rows[ROW].status == "not-implemented"
    code, out = _run(clone, home, ["acceptance", "check"])
    assert code == 0 and "{'not-implemented': 1}" in out, out


def test_a_fork_pr_reads_the_feature_its_fork_claims(
    ci: tuple[Path, Path, Path], quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #2051: a feature whose `feature.yaml` says `fork: mallory` is the feature of
    mallory's `feat/b`, and that PR's CI folds its amendments."""
    import yaml
    from fr.acceptance.fold import clear_fold_cache, effective
    from fr.artifacts import paths

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    file = quiet.feature_root("b") / "feature.yaml"
    data = yaml.safe_load(file.read_text())
    file.write_text(yaml.safe_dump({**data, "fork": "mallory"}, sort_keys=False))
    quiet.wt_commit(quiet.feature_root("b"), "chore(fr): b is mallory's fork")
    git(clone, "fetch", "-q", "origin")
    _pr_event(tmp_path, monkeypatch, clone, home, "feat/b", fork="mallory")
    clear_fold_cache()
    assert paths.read_space(clone).feature == quiet.feature_id("b")  # type: ignore[attr-defined]
    rows = {r.id: r for r in effective(clone).matrix.rows}
    assert rows[ROW].status == "unwired"


@pytest.mark.parametrize("case", ["missing-file", "malformed-file", "unset-path"])
def test_a_pull_request_run_whose_event_cannot_be_read_refuses(
    ci: tuple[Path, Path, Path],
    quiet: Product,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    """Fail closed (review of #2051): a pull_request run whose event file is missing, not JSON,
    or not named at all, names no head, and is never read as "no pull request"."""
    from fr.artifacts import paths
    from fr.settings import SettingsError

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    _pr_event(tmp_path, monkeypatch, clone, home, "feat/b")
    event = tmp_path / "event.json"
    if case == "missing-file":
        event.unlink()
    elif case == "malformed-file":
        event.write_text("{not json")
    else:
        monkeypatch.delenv("GITHUB_EVENT_PATH")
    with pytest.raises(SettingsError, match="pull request"):
        paths.read_space(clone)


def _slot_event(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, clone: Path, home: Path) -> None:
    ref = "refs/heads/fr-queue/demo/slot-2"
    tip = git(clone, "rev-parse", "HEAD").strip()
    event = tmp_path / "push.json"
    event.write_text(json.dumps({"ref": ref, "after": tip}))
    for key, value in {
        "HOME": str(home), "CI": "true", "GITHUB_ACTIONS": "true",
        "GITHUB_EVENT_NAME": "push", "GITHUB_EVENT_PATH": str(event),
        "GITHUB_REF": ref, "GITHUB_SHA": tip, "GITHUB_WORKSPACE": str(clone),
    }.items():  # fmt: skip
        monkeypatch.setenv(key, value)


def _slot_entry(clone: Path, name: str, pr: int, fork: str | None = None) -> None:
    from fr.queue_slot import Candidate, marked

    previous = git(clone, "rev-parse", "HEAD").strip()
    branch = f"feat/{name}"
    head = git(clone, "rev-parse", f"origin/{branch}").strip()
    entry = Candidate(method="merge", previous=previous, pr=pr, head=head, branch=branch, fork=fork)
    subject = f"Merge pull request #{pr} from {branch}"
    git(clone, "merge", "-q", "--no-ff", "-m", marked(subject, entry), head)


@pytest.mark.parametrize("first", ["amend", "define"])
def test_a_candidate_sees_only_rows_defined_by_its_position(
    ci: tuple[Path, Path, Path],
    quiet: Product,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    first: str,
) -> None:
    from fr.acceptance.fold import FoldError, effective

    from tests.unit.placement_product import _amend

    _, clone, home = ci
    quiet.feature("amend", amendments=[_amend("future-row", 0, "unwired")])
    quiet.feature("define", rows=[_row("future-row")])
    git(clone, "fetch", "-q", "origin")
    _slot_entry(clone, first, 1)
    _slot_entry(clone, "define" if first == "amend" else "amend", 2)
    _slot_event(tmp_path, monkeypatch, clone, home)
    if first == "amend":
        with pytest.raises(FoldError, match="unknown row future-row"):
            effective(clone)
    else:
        assert effective(clone).revisions["future-row"] == 1


def test_a_queue_push_ignores_the_live_placement_even_on_an_attached_checkout(
    ci: tuple[Path, Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.acceptance.fold import FoldError, effective
    from fr.artifacts.paths import live_space

    workspace, _, _ = ci
    git(workspace, "checkout", "-q", "-b", "fr-queue/demo/slot-2", "origin/main")
    git(workspace, "commit", "-q", "--allow-empty", "-m", "unmarked")
    _slot_event(tmp_path, monkeypatch, workspace, Path(os.environ["HOME"]))
    assert live_space(workspace) is not None
    with pytest.raises(FoldError, match="identity"):
        effective(workspace)


def test_an_extra_candidate_cannot_hide_a_merged_amendment_to_a_new_definition(
    ci: tuple[Path, Path, Path], quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.acceptance.amend import branch_refusals
    from fr.acceptance.fold import effective

    from tests.unit.placement_product import _amend

    _, clone, home = ci
    rid = "future-row"
    quiet.feature("old", amendments=[_amend(rid, 0, "unwired")])
    quiet.merge("old")
    quiet.feature("new", rows=[_row(rid)], amendments=[_amend(rid, 0, "walk-owed")])
    quiet.feature("unrelated", rows=[_row("other-row")])
    git(clone, "fetch", "-q", "origin")
    git(clone, "checkout", "-q", "--detach", "origin/main")
    for number, name in enumerate(("new", "unrelated"), 1):
        _slot_entry(clone, name, number)
        _slot_event(tmp_path, monkeypatch, clone, home)
        assert effective(clone).revisions[rid] == 2
        assert branch_refusals(clone, fetch=False).stale


def test_a_manual_workflow_on_the_queue_branch_is_not_a_slot_push(
    ci: tuple[Path, Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.acceptance.fold import effective

    _, clone, home = ci
    _slot_event(tmp_path, monkeypatch, clone, home)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    (tmp_path / "push.json").write_text('{"ref":"fr-queue/demo/slot-2","inputs":{}}')
    assert ROW in effective(clone).owners


@pytest.mark.parametrize("bases", [(0, 1), (0, 0), (1, 0)])
def test_slot_checks_all_amendments_in_landing_order(
    ci: tuple[Path, Path, Path],
    quiet: Product,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bases: tuple[int, int],
) -> None:
    from fr.acceptance.fold import effective

    from tests.unit.placement_product import _amend

    _, clone, home = ci
    quiet.feature("z", amendments=[_amend(ROW, bases[0], "unwired")])
    quiet.feature("b", amendments=[_amend(ROW, bases[1], "walk-owed")])
    quiet.feature("unrelated", amendments=[_amend(ROW, 0, "unwired")])
    git(clone, "fetch", "-q", "origin")
    _slot_entry(clone, "z", 1)
    _slot_entry(clone, "b", 2)
    _slot_event(tmp_path, monkeypatch, clone, home)
    folded = effective(clone)
    assert folded.revisions[ROW] == 2
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "walk-owed"
    code, out = _run(clone, home, ["acceptance", "check", "--no-fetch"])
    if bases == (0, 1):
        assert code == 0, out
    else:
        assert code == 2 and "stale amendment base" in out and ROW in out, out


def test_invalid_v1_amendment_in_a_later_slot_candidate_refuses(
    ci: tuple[Path, Path, Path], quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.placement_product import _amend

    _, clone, home = ci
    quiet.feature("first", amendments=[_amend(ROW, 0, "unwired")])
    quiet.feature("second", amendments=[_amend(ROW, 1, "local")])
    git(clone, "fetch", "-q", "origin")
    _slot_entry(clone, "first", 1)
    _slot_entry(clone, "second", 2)
    _slot_event(tmp_path, monkeypatch, clone, home)
    code, out = _run(clone, home, ["acceptance", "check", "--no-fetch"])
    assert code == 2 and "carries `local`" in out and ROW in out, out
    assert not git(clone, "status", "--porcelain")


def test_a_stale_earlier_candidate_fails_even_with_an_artifactless_tip(
    ci: tuple[Path, Path, Path], quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.placement_product import _amend

    _, clone, home = ci
    quiet.feature("b", amendments=[_amend(ROW, 0, "unwired")])
    quiet.feature("other", amendments=[_amend(ROW, 0, "walk-owed")])
    quiet.merge("other")
    git(clone, "fetch", "-q", "origin")
    git(clone, "checkout", "-q", "--detach", "origin/main")
    _slot_entry(clone, "b", 1)
    from fr.queue_slot import Candidate, marked

    entry = Candidate(method="squash", previous=git(clone, "rev-parse", "HEAD").strip(),
                      pr=2, head="b" * 40, branch="fix/no-artifacts", fork=None)  # fmt: skip
    git(clone, "commit", "-q", "--allow-empty", "-m", marked("later (#2)", entry))
    _slot_event(tmp_path, monkeypatch, clone, home)
    code, out = _run(clone, home, ["acceptance", "check", "--no-fetch"])
    assert code == 2 and "stale amendment base" in out and "revision 1" in out, out


@pytest.mark.parametrize("owner", [None, "mallory", "other"])
def test_a_queue_slot_matches_the_branch_and_fork_together(
    ci: tuple[Path, Path, Path],
    quiet: Product,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owner: str | None,
) -> None:
    import yaml
    from fr.acceptance.fold import effective

    _, clone, home = ci
    _in_flight_amendment(quiet, clone)
    file = quiet.feature_root("b") / "feature.yaml"
    file.write_text(yaml.safe_dump({**yaml.safe_load(file.read_text()), "fork": "mallory"}))
    quiet.wt_commit(file.parent, "fork owns b")
    git(clone, "fetch", "-q", "origin")
    _slot_entry(clone, "b", 1, fork=owner)
    _slot_event(tmp_path, monkeypatch, clone, home)
    rows = {r.id: r for r in effective(clone).matrix.rows}
    assert rows[ROW].status == ("unwired" if owner == "mallory" else "not-implemented")


@pytest.mark.parametrize(
    "case", ["missing", "bad", "duplicate", "repeated-key", "fork", "head", "event", "sha"]
)
def test_unknown_or_inconsistent_slot_never_passes_as_merged_only(
    ci: tuple[Path, Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    from fr.queue_slot import Candidate, marked

    _, clone, home = ci
    entry = Candidate(method="merge" if case == "head" else "squash",
                      previous=git(clone, "rev-parse", "HEAD").strip(),
                      pr=1, head="a" * 40, branch="feat/b", fork=None)  # fmt: skip
    valid = marked("PR (#1)", entry)
    message = {
        "missing": "ordinary commit",
        "bad": "PR\n\nfr-queue-v1: {",
        "duplicate": valid + "\n" + valid,
        "repeated-key": valid.replace('"pr":1', '"pr":2,"pr":1'),
        "fork": valid.replace(',"fork":null', ""),
    }.get(case, valid)
    git(clone, "commit", "-q", "--allow-empty", "-m", message)
    _slot_event(tmp_path, monkeypatch, clone, home)
    if case == "event":
        monkeypatch.delenv("GITHUB_EVENT_PATH")
    if case == "sha":
        monkeypatch.setenv("GITHUB_SHA", "c" * 40)
    code, out = _run(clone, home, ["acceptance", "check", "--no-fetch"])
    assert code != 0 and "queue" in out and "Traceback" not in out, out
