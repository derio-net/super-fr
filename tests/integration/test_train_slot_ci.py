"""The real release program, queue writer, docs gate and tag judge on a private remote."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.docs.gate import evaluate
from fr.docs.model import DocsConfig
from fr.queue_slot import Candidate, Release, marked
from fr.triage.queue_exec import ReleaseRun, build
from fr.triage.queue_release import ReleaseInputs, ReleaseProgramError, parse_answer
from fr.triage.queue_release_exec import build_release_train

from tests.integration.queue_git import SCOPE, git, world
from tests.unit.test_release_check import BASE, BOT_EMAIL, BOT_NAME, REPO, _git, _release, rc
from tests.unit.test_release_forge import _seed

sys.path.insert(0, str(REPO / "scripts"))
import version_surfaces as vs  # noqa: E402
from queue_docs import docs_head  # noqa: E402

pytestmark = pytest.mark.own_artifacts


@pytest.mark.parametrize("only", [False, True])
def test_rebuilt_slot_passes_tag_judge_and_docs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, only: bool
) -> None:
    w = world(tmp_path)
    files = tmp_path / "surfaces"
    _seed(files)
    scripts = ("release_program", "changes", "forge_env", "installable", "version_surfaces",
               "versions")  # fmt: skip
    page = "---\ncovers: [packages/demo/pyproject.toml]\nreviewed: 2026-12-18 current\n---\n"
    base = w.move_main(
        {
            **{
                p.relative_to(files).as_posix(): p.read_text()
                for p in files.rglob("*")
                if p.is_file()
            },
            **{f"scripts/{s}.py": (REPO / "scripts" / f"{s}.py").read_text() for s in scripts},
            "components.md": page,
        }
    )
    tag = f"v{BASE}"
    tags = {tag: base}
    if only:
        # A requested final must exceed the last final, not the RC on main (d-r1).
        paths = vs.write_version(files, "4.24.0-rc.1")
        base = w.move_main({p: (files / p).read_text() for p in paths})
        tags["v4.24.0-rc.1"] = base
    else:
        w.pr(1, {"a.txt": "new\n", ".changes/p.yaml": "bump: patch\nsummary: change\n"})
    w.fetch()
    for name, commit in tags.items():
        git(w.clone, "tag", name, commit)
    inputs = ReleaseInputs(tags=tags, last_final=tag, since=None, merged=[],
                           earlier={}, fr_sha=None)  # fmt: skip
    run = ReleaseRun(("python3", "scripts/release_program.py"), lambda _: inputs)
    # Force the second commit-tree call down the date retry path on a rebuild.
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_DATE", "@1797500000 +0000")
        monkeypatch.setenv(f"GIT_{role}_NAME", "tester")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "tester@example.invalid")

    def generate(previous: str | None) -> str:
        if only:
            release = build_release_train(
                w.checkout,
                base,
                scope=SCOPE,
                scratch=w.scratch,
                run=run,
                slot=1,
                lease=previous,
                now=lambda: datetime(2026, 12, 18, tzinfo=UTC),
                record=lambda _: None,
                version="4.23.1",
            )
            assert release is not None
            return release.sha
        (slot,) = build(w.checkout, base, [w.entry(1)], "merge", None, scope=SCOPE,
                        slots=(1,), scratch=w.scratch, release=run)  # fmt: skip
        assert git(w.clone, "show", "-s", "--format=%an %cn", slot.sha) == "tester tester"
        assert slot.release is not None
        return slot.tip

    first = generate(None)
    rebuilt = generate(first)
    assert first != rebuilt
    for tip in (first, rebuilt):
        git(w.clone, "checkout", "-q", "--detach", tip)
        verdict = rc.judge(w.clone, lambda: [])
        assert verdict.version == ("4.23.1" if only else "4.23.1-rc.1"), verdict.why
        identity = git(w.clone, "show", "-s", "--format=%an %ae %cn %ce")
        assert identity.split() == [BOT_NAME, BOT_EMAIL] * 2

    git(w.clone, "checkout", "-q", "--detach", docs_head(w.clone))
    outcome = evaluate(
        w.clone, DocsConfig(pages=["components.md"]), "origin/main", "repo", one_change=False
    )
    assert not outcome.findings
    assert outcome.changed == (None if only else [".changes/p.yaml", "a.txt"])


@pytest.mark.parametrize("bad", [1, "true", None, {"name": "someone"}])
def test_program_cannot_supply_an_identity(bad: object) -> None:
    answer = {"schema": 1, "release": "rc", "version": "1.0.0-rc.1", "message": "release"}
    with pytest.raises(ReleaseProgramError, match="github_actions_bot"):
        parse_answer(json.dumps({**answer, "github_actions_bot": bad}))


def test_program_without_opt_in_keeps_the_clone_identity(tmp_path: Path) -> None:
    from tests.integration.test_queue_build import _built_on, _release_world, _run

    w = _release_world(tmp_path)
    (slot,) = _built_on(w, w.main(), [1], release=_run())
    assert slot.release is not None
    assert git(w.clone, "show", "-s", "--format=%an %cn", slot.tip) == "test test"


@pytest.fixture
def product(tmp_path: Path) -> Path:
    w = world(tmp_path)
    repo = w.clone
    _seed(repo)
    (repo / "components.md").write_text(
        "---\ncovers: [packages/demo/pyproject.toml]\nreviewed: 2026-12-18 current\n---\n"
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    return repo


def test_identical_untagged_release_keeps_the_tip(product: Path) -> None:
    repo = product
    git(repo, "tag", f"v{BASE}")
    (repo / ".changes/fix-a.yaml").write_text("bump: patch\nsummary: a fix\n")
    git(repo, "add", ".changes/fix-a.yaml")
    git(repo, "commit", "-qm", "fix")
    first = _release(repo, "4.23.1")
    git(repo, "update-ref", "refs/remotes/origin/main", first)
    msg = marked(git(repo, "log", "-1", "--format=%B"), Release(previous=first, only=True),
                 root=repo)  # fmt: skip
    _git(repo, "commit", "-q", "--allow-empty", "-m", msg, bot=True)
    assert rc.judge(repo, lambda: []).version == "4.23.1"
    assert docs_head(repo) == git(repo, "rev-parse", "HEAD")


def test_a_release_cannot_hide_a_gitlink_ignored_by_the_checkout(product: Path) -> None:
    repo = product
    old = git(repo, "rev-parse", "HEAD")
    (repo / ".gitmodules").write_text(
        '[submodule "vendor"]\n\tpath = vendor\n\turl = ./vendor\n\tignore = all\n'
    )
    git(repo, "add", ".gitmodules")
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{old},vendor")
    git(repo, "commit", "-qm", "submodule")
    parent = git(repo, "rev-parse", "HEAD")
    git(repo, "update-ref", "refs/remotes/origin/main", parent)
    git(repo, "add", "--", *vs.write_version(repo, "4.23.1"))
    git(repo, "update-index", "--cacheinfo", f"160000,{parent},vendor")
    msg = marked("release: v4.23.1", Release(previous=parent, only=True), root=repo)
    git(repo, "commit", "-qm", msg)
    assert git(repo, "rev-parse", "HEAD:vendor") == parent
    with pytest.raises(ValueError, match="version"):
        docs_head(repo)


@pytest.fixture
def candidate(product: Path) -> Path:
    repo = product
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "update-ref", "refs/remotes/origin/main", base)
    path = repo / "packages/demo/pyproject.toml"
    path.write_text(path.read_text() + 'dependencies = ["example"]\n')
    record = Candidate(method="squash", previous=base, head="b" * 40, pr=1,
                       branch="feat/example", fork=None)  # fmt: skip
    git(repo, "commit", "-qam", marked("dependency (#1)", record, root=repo))
    return repo


def _tip(repo: Path, version: str) -> None:
    record = Release(previous=git(repo, "rev-parse", "HEAD"), only=False)
    git(repo, "commit", "-qam", marked(f"release: v{version}", record, root=repo))


def test_a_dependency_edit_in_a_bumped_file_still_needs_its_page(candidate: Path) -> None:
    repo = candidate
    head = git(repo, "rev-parse", "HEAD")
    assert docs_head(repo) == head
    vs.write_version(repo, "4.23.1")
    _tip(repo, "4.23.1")
    git(repo, "checkout", "-q", "--detach", docs_head(repo))
    outcome = evaluate(
        repo, DocsConfig(pages=["components.md"]), "origin/main", "repo", one_change=False
    )
    assert outcome.changed == ["packages/demo/pyproject.toml"]
    assert [f.kind for f in outcome.findings] == ["stale"]


@pytest.mark.parametrize("case", ["rc.0", "wrong", "mixed", "other", "mode", "partial"])
def test_a_suspect_release_is_not_stripped(candidate: Path, case: str) -> None:
    repo = candidate
    path = repo / "packages/demo/pyproject.toml"
    before = path.read_bytes()
    vs.write_version(repo, "4.23.1")
    subject = "4.23.1"
    if case == "rc.0":
        subject += "-rc.0"
    elif case == "wrong":
        subject = "4.23.2"
    elif case == "mixed":
        path.write_text(path.read_text().replace("example", "different"))
    elif case == "other":
        (repo / "README.md").write_text("extra\n")
    elif case == "mode":
        path.chmod(0o755)
    else:
        path.write_bytes(before)
    _tip(repo, subject)
    with pytest.raises(ValueError):
        docs_head(repo)
