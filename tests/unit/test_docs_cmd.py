"""`fr docs check` and `status` over real tmp git repos (docs-currency R1, R3, R6-R8)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fr.cli import app
from typer.testing import CliRunner

runner = CliRunner()

PAGE = "---\ntitle: A\ncovers:\n  - src/*.py\nreviewed: 2026-11-11 first\n---\n# A\n"
CONFIG = "pages:\n  - docs/*.md\n"


def git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def commit(root: Path, msg: str = "c") -> None:
    git(root, "add", "-A")
    git(root, "commit", "-qm", msg)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo on `main` with a bare origin, a config, one page and one covered file."""
    origin = tmp_path / "origin.git"
    root = tmp_path / "work"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    git(root, "remote", "add", "origin", str(origin))
    (root / ".fr").mkdir()
    (root / ".fr" / "docs.yaml").write_text(CONFIG)
    (root / "docs").mkdir()
    (root / "docs" / "a.md").write_text(PAGE)
    (root / "src").mkdir()
    (root / "src" / "x.py").write_text("x = 1\n")
    commit(root, "base")
    git(root, "push", "-q", "origin", "main")
    git(root, "fetch", "-q", "origin")
    git(root, "remote", "set-head", "origin", "main")
    git(root, "checkout", "-q", "-b", "feature")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    return root


def porcelain(root: Path) -> str:
    return git(root, "status", "--porcelain")


def test_no_config_is_nothing_to_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    monkeypatch.setenv("FR_REPO_ROOT", str(tmp_path))
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 0, r.output
    assert "nothing to check" in r.output


def test_a_bad_config_exits_2(repo: Path) -> None:
    (repo / ".fr" / "docs.yaml").write_text("pages: [a]\nbogus: 1\n")
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 2, r.output
    assert ".fr/docs.yaml" in r.output


def test_a_stale_page_exits_1_with_both_fixes(repo: Path) -> None:
    (repo / "src" / "x.py").write_text("x = 2\n")
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 1, r.output
    assert "docs/a.md" in r.output and "src/x.py" in r.output
    assert "edit the page" in r.output and "reviewed" in r.output


def test_touching_the_page_passes(repo: Path) -> None:
    (repo / "src" / "x.py").write_text("x = 2\n")
    (repo / "docs" / "a.md").write_text(PAGE.replace("first", "second"))
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 0, r.output


def test_a_rename_counts_both_sides(repo: Path) -> None:
    git(repo, "mv", "src/x.py", "other.py")
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 1, r.output
    assert "src/x.py" in r.output


def test_a_rename_into_a_covered_path_counts_the_new_side(repo: Path) -> None:
    (repo / "other.txt").write_text("o\n")
    commit(repo)
    git(repo, "branch", "mid")
    git(repo, "mv", "other.txt", "src/new.py")
    commit(repo)
    r = runner.invoke(app, ["docs", "check", "--base", "mid"])
    assert r.exit_code == 1, r.output
    assert "src/new.py" in r.output


def test_a_deleted_covered_file_makes_its_page_stale(repo: Path) -> None:
    git(repo, "rm", "-q", "src/x.py")
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 1, r.output
    assert "src/x.py" in r.output


def test_a_config_that_selects_no_page_exits_2(repo: Path) -> None:
    (repo / ".fr" / "docs.yaml").write_text("pages:\n  - dcos/*.md\n")
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 2, r.output
    assert "selects no page" in r.output


def test_unpushed_commits_on_the_default_branch_are_structure_only(repo: Path) -> None:
    git(repo, "checkout", "-q", "main")
    (repo / "src" / "x.py").write_text("x = 2\n")
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 0, r.output
    assert "structure only" in r.output
    r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
    assert r.exit_code == 1, r.output


def test_base_is_honoured(repo: Path) -> None:
    (repo / "src" / "x.py").write_text("x = 2\n")
    commit(repo)
    git(repo, "branch", "mid")
    r = runner.invoke(app, ["docs", "check", "--base", "mid"])
    assert r.exit_code == 0, r.output
    r = runner.invoke(app, ["docs", "check", "--base", "main"])
    assert r.exit_code == 1, r.output


def test_an_unresolvable_base_exits_2(repo: Path) -> None:
    r = runner.invoke(app, ["docs", "check", "--base", "no-such-ref"])
    assert r.exit_code == 2, r.output
    git(repo, "remote", "remove", "origin")
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 2, r.output


def test_on_the_default_branch_only_structure_is_checked(repo: Path) -> None:
    git(repo, "checkout", "-q", "main")
    (repo / "src" / "x.py").write_text("x = 2\n")
    commit(repo)
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 0, r.output
    (repo / "docs" / "a.md").write_text("# no front matter\n")
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 1 and "front matter" in r.output


def test_status_lists_pages_and_json_matches(repo: Path) -> None:
    r = runner.invoke(app, ["docs", "status"])
    assert r.exit_code == 0, r.output
    assert "docs/a.md" in r.output and "src/*.py" in r.output and "2026-11-11 first" in r.output
    j = runner.invoke(app, ["docs", "status", "--json"])
    data = json.loads(j.output)
    assert data["pages"] == [
        {
            "path": "docs/a.md",
            "covers": ["src/*.py"],
            "reviewed": "2026-11-11 first",
            "reviewed_in": "docs/a.md",
        }
    ]
    assert data["errors"] == []


def test_status_shows_the_latest_stamp_of_files_and_line(repo: Path) -> None:
    (repo / "docs" / "b.md").write_text("---\ncovers:\n  - src/x.py\n---\n# B\n")
    (repo / "docs" / "c.md").write_text("---\ncovers: []\n---\n# C\n")
    (repo / ".docs-reviews").mkdir()
    for name, date in (("one", "2026-12-24"), ("two", "2026-12-24"), ("old", "2026-11-01")):
        (repo / ".docs-reviews" / f"{name}.yaml").write_text(
            f"reviewed: {date}\npages:\n  docs/a.md: {name} note\n  docs/b.md: {name} b\n"
        )
    (repo / ".docs-reviews" / "bad.yaml").write_text("- not a stamp\n")
    commit(repo)
    r = runner.invoke(app, ["docs", "status"])
    assert r.exit_code == 0, r.output
    assert "reviewed: 2026-12-24 two note (.docs-reviews/two.yaml)" in r.output
    assert "reviewed: (none)" in r.output
    assert ".docs-reviews/bad.yaml: is not a mapping" in r.output
    data = json.loads(runner.invoke(app, ["docs", "status", "--json"]).output)
    by_path = {p["path"]: p for p in data["pages"]}
    assert by_path["docs/b.md"]["reviewed"] == "2026-12-24 two b"
    assert by_path["docs/b.md"]["reviewed_in"] == ".docs-reviews/two.yaml"
    assert by_path["docs/c.md"]["reviewed"] is None
    assert by_path["docs/c.md"]["reviewed_in"] is None
    assert [e["path"] for e in data["errors"]] == [".docs-reviews/bad.yaml"]


def test_the_commands_write_nothing(repo: Path) -> None:
    (repo / "src" / "x.py").write_text("x = 2\n")
    stamp(repo, "feature", "still true after x became 2")
    commit(repo)
    before = porcelain(repo)
    heads = git(repo, "for-each-ref")
    for args in (
        ["docs", "check"],
        ["docs", "check", "--base", "origin/main"],
        ["docs", "status"],
        ["docs", "status", "--json"],
    ):
        runner.invoke(app, args)
    assert porcelain(repo) == before
    assert git(repo, "for-each-ref") == heads


# --- review stamps over real commits (spec 2026-12-batch-reviewed-note-conflicts R2-R6) ---


def stamp(root: Path, name: str, note: str, page: str = "docs/a.md") -> str:
    rel = f".docs-reviews/{name}.yaml"
    (root / ".docs-reviews").mkdir(exist_ok=True)
    (root / rel).write_text(f"reviewed: 2026-12-24\npages:\n  {page}: {note}\n")
    return rel


def on_main(root: Path, *paths: str) -> None:
    """Commit what the callback wrote on `main`, push it, and branch `feature` from it again."""
    git(root, "checkout", "-q", "main")
    for rel, text in zip(paths[::2], paths[1::2], strict=True):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    commit(root, "on main")
    git(root, "push", "-q", "origin", "main")
    git(root, "fetch", "-q", "origin")
    git(root, "checkout", "-q", "-B", "feature")


OLD = ".docs-reviews/old.yaml"
OLD_TEXT = "reviewed: 2026-12-01\npages:\n  docs/a.md: an old note\n"


def change_code(root: Path, text: str = "x = 2\n", rel: str = "src/x.py") -> None:
    (root / rel).write_text(text)


def test_adding_a_stamp_file_passes(repo: Path) -> None:
    change_code(repo)
    stamp(repo, "feature", "still true after x became 2")
    commit(repo)
    for args in (["docs", "check"], ["docs", "check", "--base", "origin/main"]):
        r = runner.invoke(app, args)
        assert r.exit_code == 0, r.output


def test_a_stamp_file_on_the_merge_base_does_not_count(repo: Path) -> None:
    on_main(repo, OLD, OLD_TEXT)
    change_code(repo)
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 1 and "stale: docs/a.md" in r.output, r.output
    assert f"in {OLD}, was already there" in r.output


@pytest.mark.parametrize("kind", ["symlink", "submodule"])
def test_a_stamp_entry_that_is_no_file_is_bad_in_every_mode(repo: Path, kind: str) -> None:
    rel = ".docs-reviews/odd.yaml"
    (repo / ".docs-reviews").mkdir()
    if kind == "symlink":
        (repo / rel).symlink_to("nowhere.yaml")
        git(repo, "add", rel)
    else:
        head = git(repo, "rev-parse", "HEAD").strip()
        git(repo, "update-index", "--add", "--cacheinfo", f"160000,{head},{rel}")
    git(repo, "commit", "-qm", "odd entry")
    for args in (["docs", "check", "--base", "origin/main"], ["docs", "check"]):
        r = runner.invoke(app, args)
        assert r.exit_code == 1 and f"bad-stamp: {rel}" in r.output, r.output
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--ff-only", "feature")
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 1 and f"bad-stamp: {rel}" in r.output, r.output
    r = runner.invoke(app, ["docs", "status"])
    assert r.exit_code == 0 and rel in r.output, r.output


def test_a_stamp_file_deleted_but_not_staged_does_not_stop_status(repo: Path) -> None:
    on_main(repo, OLD, OLD_TEXT)
    (repo / OLD).unlink()
    r = runner.invoke(app, ["docs", "status"])
    assert r.exit_code == 0 and OLD in r.output, r.output


@pytest.mark.parametrize("copy", [False, True], ids=["git-mv", "copy"])
def test_renaming_or_copying_an_old_stamp_does_not_count(repo: Path, copy: bool) -> None:
    on_main(repo, OLD, OLD_TEXT)
    change_code(repo)
    if copy:
        (repo / ".docs-reviews" / "feature.yaml").write_text(OLD_TEXT)
    else:
        git(repo, "mv", OLD, ".docs-reviews/feature.yaml")
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 1, r.output
    assert "stale: docs/a.md" in r.output and OLD in r.output
    assert "mixed-stamps" not in r.output
    r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
    assert r.exit_code == 1, r.output
    assert ("mixed-stamps" in r.output) is not copy


def test_deleting_an_old_stamp_and_adding_one_is_a_mix_only_with_base(repo: Path) -> None:
    on_main(repo, OLD, OLD_TEXT)
    change_code(repo)
    git(repo, "rm", "-q", OLD)
    stamp(repo, "feature", "still true after x became 2")
    commit(repo)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 0, r.output
    r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
    assert r.exit_code == 1 and "mixed-stamps" in r.output, r.output
    assert OLD in r.output and ".docs-reviews/feature.yaml" in r.output


def test_a_revert_that_restores_the_deleted_stamp_passes(repo: Path) -> None:
    """R5: a revert of a merged stamp-only pull request deletes its stamp. Restoring the
    file and adding the revert's own stamp passes; the bare revert is refused."""
    git(repo, "checkout", "-q", "main")
    stamp(repo, "merged", "still true after x became 2")
    change_code(repo)
    commit(repo, "merged pull request")
    merged = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    git(repo, "checkout", "-q", "-B", "feature")
    git(repo, "revert", "--no-edit", merged)
    stamp(repo, "revert-merged", "still true once the revert puts x back")
    commit(repo, "revert's stamp")
    r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
    assert r.exit_code == 1 and "mixed-stamps" in r.output, r.output
    assert "restore" in r.output
    git(repo, "checkout", merged, "--", ".docs-reviews/merged.yaml")
    commit(repo, "restore the merged stamp")
    r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
    assert r.exit_code == 0, r.output


def test_an_entry_written_into_an_old_file_does_not_count(repo: Path) -> None:
    on_main(repo, OLD, OLD_TEXT)
    change_code(repo)
    (repo / OLD).write_text(OLD_TEXT.replace("an old note", "still true after x became 2"))
    commit(repo)
    r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
    assert r.exit_code == 1, r.output
    assert OLD in r.output and "does not hold yet" in r.output


def test_a_malformed_stamp_file_is_bad_on_the_default_branch_too(repo: Path) -> None:
    on_main(repo, ".docs-reviews/bad.yaml", "reviewed: 2026-02-30\npages:\n  docs/a.md: x\n")
    git(repo, "checkout", "-q", "main")
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 1, r.output
    assert "bad-stamp: .docs-reviews/bad.yaml" in r.output


@pytest.mark.parametrize("staged", [False, True], ids=["untracked", "staged"])
def test_a_stamp_file_that_is_not_committed_does_not_count(repo: Path, staged: bool) -> None:
    change_code(repo)
    commit(repo)
    stamp(repo, "feature", "still true after x became 2")
    if staged:
        git(repo, "add", "-A")
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 1 and "stale: docs/a.md" in r.output, r.output


def test_a_new_stamp_for_no_page_is_bad_with_base(repo: Path) -> None:
    stamp(repo, "feature", "a page that never was", page="docs/nope.md")
    commit(repo)
    r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
    assert r.exit_code == 1 and "bad-stamp" in r.output and "docs/nope.md" in r.output
    assert runner.invoke(app, ["docs", "check"]).exit_code == 0


@pytest.mark.parametrize("first", ["one", "two"])
def test_two_branches_that_each_stamp_merge_and_pass(repo: Path, first: str) -> None:
    for name, rel in (("one", "src/x.py"), ("two", "src/y.py")):
        git(repo, "checkout", "-q", "-B", name, "origin/main")
        change_code(repo, f"# {name}\n", rel)
        stamp(repo, name, f"still true after {rel} changed")
        commit(repo, name)
        r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
        assert r.exit_code == 0, r.output
    second = "two" if first == "one" else "one"
    git(repo, "checkout", "-q", first)
    git(repo, "merge", "-q", "--no-edit", second)
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 0, r.output


def test_a_page_renamed_by_one_branch_and_stamped_by_another_passes_combined(
    repo: Path,
) -> None:
    git(repo, "checkout", "-q", "-B", "rename", "origin/main")
    git(repo, "mv", "docs/a.md", "docs/b.md")
    commit(repo, "rename")
    git(repo, "checkout", "-q", "-B", "stamp", "origin/main")
    change_code(repo)
    stamp(repo, "stamp", "still true after x became 2")
    commit(repo, "stamp")
    git(repo, "merge", "-q", "--no-edit", "rename")
    r = runner.invoke(app, ["docs", "check"])
    assert r.exit_code == 0, r.output


def test_a_stamp_merged_to_main_after_the_branch_was_cut_changes_nothing(repo: Path) -> None:
    """R2, R5: the change is judged from the merge base, not from the base's tip."""
    change_code(repo)
    stamp(repo, "feature", "still true after x became 2")
    commit(repo)
    git(repo, "checkout", "-q", "main")
    stamp(repo, "other", "still true after another change")
    commit(repo, "another pull request")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    git(repo, "checkout", "-q", "feature")
    r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
    assert r.exit_code == 0, r.output


def test_an_executable_stamp_with_a_non_ascii_name_counts(repo: Path) -> None:
    change_code(repo)
    rel = stamp(repo, "café", "still true after x became 2")
    (repo / rel).chmod(0o755)
    commit(repo)
    r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
    assert r.exit_code == 0, r.output
    assert "still true after x became 2" in runner.invoke(app, ["docs", "status"]).output


@pytest.mark.parametrize(
    ("raw", "why"),
    [
        (OLD_TEXT.replace("note", "caf\xe9").encode("latin-1"), "unreadable"),
        (OLD_TEXT.encode() + b"\n" * (256 * 1024), "larger than 256 KiB"),
    ],
    ids=["latin-1", "too-large"],
)
def test_a_stamp_file_that_cannot_be_read_is_named_in_every_mode(
    repo: Path, raw: bytes, why: str
) -> None:
    (repo / ".docs-reviews").mkdir()
    (repo / OLD).write_bytes(raw)
    commit(repo)
    for args in (["docs", "check", "--base", "origin/main"], ["docs", "status"]):
        r = runner.invoke(app, args)
        assert r.exit_code == (1 if "check" in args else 0), r.output
        assert OLD in r.output and why in r.output, r.output


def test_the_git_calls_do_not_grow_with_the_stamp_files(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counts: list[int] = []
    for many in (1, 50):
        git(repo, "checkout", "-q", "-B", f"n{many}", "origin/main")
        change_code(repo)
        for i in range(many):
            stamp(repo, f"s{i}", f"still true after change {i}")
        commit(repo)
        spawned: list[object] = []
        real = subprocess.Popen

        class Counted(real):  # type: ignore[misc, valid-type]
            def __init__(self, args: object, *rest: object, **kw: object) -> None:
                spawned.append(args)
                super().__init__(args, *rest, **kw)  # type: ignore[arg-type]

        monkeypatch.setattr(subprocess, "Popen", Counted)
        r = runner.invoke(app, ["docs", "check", "--base", "origin/main"])
        monkeypatch.setattr(subprocess, "Popen", real)
        assert r.exit_code == 0, r.output
        counts.append(len(spawned))
    assert counts[0] == counts[1]
