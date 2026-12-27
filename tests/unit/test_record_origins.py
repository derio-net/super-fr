"""A step record refuses a new row whose origin names nothing (gh#2264): the wrong name is
found at `brainstorm`, not at a later `fr acceptance check`. An origin fr cannot read is
said and never refused."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.acceptance.origin import origin_problems
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.record.model import RECORD_SCHEMA_VERSION
from fr.run.model import load_run_state

from tests.integration.test_fr_goal_shape import _workspace
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.record_support import RUN, commit_all, fr, snapshot, write_record
from tests.unit.requirements_support import seed_requirements
from tests.unit.settings_repo import git, make_repo

__all__ = ["quiet"]

pytestmark = pytest.mark.own_artifacts

SPEC = f"{ARTIFACT_ROOT}/specs/2026-12-01-w-design.md"


def _at_brainstorm(tmp_path: Path) -> Path:
    root = _workspace(tmp_path, "feat/o")
    seed_requirements(root, SPEC)
    commit_all(root, "spec")
    for argv in (
        ["run", "start", "fr-goal", "--branch", "feat/o", "--run-id", RUN],
        ["run", "advance", RUN],
    ):
        out = fr(root, argv)
        assert out.exit_code == 0, (argv, out.output)
    return root


def _resolve(root: Path, *origins: str):
    row = {"id": "new-row", "capability": "W", "acceptance": "it works",
           "origin": list(origins), "status": "not-implemented"}  # fmt: skip
    record = write_record(
        root,
        {"schema_version": RECORD_SCHEMA_VERSION, "run": RUN, "step": "brainstorm",
         "outcome": "done", "emitted": {"spec": SPEC}, "evidence": {"answered_by": "agent"},
         "acceptance": [row]},
    )  # fmt: skip
    before = snapshot(root)
    argv = ["run", "resolve", RUN, "--step", "brainstorm", "--record", str(record)]
    return fr(root, [*argv, "--no-advance"]), before


def test_wrong_origins_keep_brainstorm_open_and_a_corrected_record_passes(tmp_path: Path) -> None:
    root = _at_brainstorm(tmp_path)
    for origin, why in (
        ("spec:2026-12-01-x#R1", "no spec '2026-12-01-x'"),
        ("spec:2026-12-01-w#R9", "lists no R9 (it lists R1)"),
        ("spec:2026-12-01-w#r1", "lists no r1"),
        ("spec:2026-12-01-w#R01", "lists no R01"),
        ("spec:2026-12-01-w#R1,R2", "lists no R1,R2"),
        (f"t:{ARTIFACT_ROOT}/specs/2026-12-01-y-design.md#R1", "no spec '2026-12-01-y'"),
    ):
        out, before = _resolve(root, origin)
        assert out.exit_code == 2, out.output
        said = " ".join(out.output.split())
        assert "new-row" in said and why in said, said
        assert snapshot(root) == before
        assert load_run_state(root, RUN).steps["brainstorm"].state != "done"
    out, _ = _resolve(root, "spec:2026-12-01-w#R1")
    assert out.exit_code == 0, out.output
    assert load_run_state(root, RUN).steps["brainstorm"].state == "done"


def test_an_older_rows_dead_origin_does_not_block_a_valid_new_row(tmp_path: Path) -> None:
    root = _at_brainstorm(tmp_path)
    fragment = next((root / "docs/acceptance/features").glob("*.yaml"))
    fragment.write_text(
        fragment.read_text().replace(SPEC, f"{ARTIFACT_ROOT}/specs/2020-gone-design.md")
    )
    commit_all(root, "old debt")
    out, _ = _resolve(root, "spec:2026-12-01-w#R1")
    assert out.exit_code == 0, out.output


@pytest.mark.parametrize(
    "text",
    ["# w\n", "# w\n\n## Requirements\n\nR2. b\nR1. a\n", b"# w \xff\n"],
    ids=["no-list", "broken-list", "not-utf8"],
)
def test_an_origin_fr_cannot_read_is_said_and_never_refused(
    tmp_path: Path, text: str | bytes
) -> None:
    root = make_repo(tmp_path)
    spec = root / SPEC
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_bytes(text if isinstance(text, bytes) else text.encode())
    found = origin_problems(["spec:2026-12-01-w#R1"], root)
    assert found.invalid == []
    assert len(found.unread) == 1 and "spec:2026-12-01-w#R1" in found.unread[0]


def test_a_spec_directory_fr_may_not_read_is_said_and_never_refused(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    (root / SPEC).parent.mkdir(parents=True, exist_ok=True)
    (root / SPEC).write_text("# w\n")
    _unread_when_shut((root / SPEC).parent, root, "spec:2026-12-01-w#R1")


def test_a_feature_directory_fr_may_not_read_is_said_and_never_refused(quiet) -> None:
    fid = quiet.layout().new_feature("feat/other")
    spec = quiet.layout().path("spec", fid, feature=fid)
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text("# other\n\n## Requirements\n\nR1. It shows.\n")
    _unread_when_shut(spec.parent, quiet.root, f"spec:{fid}#R1")


def _unread_when_shut(directory: Path, root: Path, ref: str) -> None:
    directory.chmod(0)
    try:
        if os.access(directory, os.R_OK):
            pytest.skip("this user reads every directory")
        found = origin_problems([ref], root)
    finally:
        directory.chmod(0o755)
    assert found.invalid == [] and len(found.unread) == 1


def test_a_broken_feature_file_hides_a_spec_and_never_refuses(quiet) -> None:
    fid = quiet.layout().new_feature("feat/other")
    book = quiet.layout().path("spec", fid, feature=fid).parent / "feature.yaml"
    book.parent.mkdir(parents=True, exist_ok=True)
    book.write_text("<<<<<<< ours\n")
    found = origin_problems(["spec:2026-12-01-old#R1"], quiet.root)
    assert found.invalid == [] and "feature fr cannot read" in found.unread[0]


def _another_host_pushes(quiet, files: dict[str, str]) -> None:
    """*files* on the fetched `origin/fr`, while the local worktree has a commit of its own."""
    wt = quiet.space.root
    before = git(wt, "rev-parse", "HEAD").strip()
    for rel, text in files.items():
        (wt / rel).parent.mkdir(parents=True, exist_ok=True)
        (wt / rel).write_text(text)
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "theirs")
    git(wt, "push", "-q", "origin", "HEAD:fr")
    git(wt, "fetch", "-q", "origin", "+refs/heads/fr:refs/remotes/origin/fr")
    git(wt, "reset", "-q", "--hard", before)
    git(wt, "commit", "-q", "--allow-empty", "-m", "ours")


def test_a_quiet_checkout_that_is_behind_refuses_only_its_own_specs_requirements(quiet) -> None:
    fid = quiet.layout().new_feature("feat/view")
    own = quiet.layout().path("spec", fid, feature=fid)
    here = "features/2026-12/theirs"
    spec = "# theirs\n\n## Requirements\n\nR1. It shows.\n"
    _another_host_pushes(
        quiet,
        {f"{here}/feature.yaml": "fr_schema: 1\nbranch: feat/theirs\n", f"{here}/spec.md": spec},
    )
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text(spec)
    refs = ["spec:2026-12-theirs#R1", "spec:2026-12-nobodys#R1", "epic:shop#D1"]
    found = origin_problems([*refs, f"spec:{fid}#R9"], quiet.root, own)
    assert len(found.unread) == 3 and all("`fr push`" in u for u in found.unread)
    assert len(found.invalid) == 1 and "lists no R9" in found.invalid[0]


def test_a_requirement_an_older_pushed_spec_lists_is_wrong_when_this_checkout_is_ahead(
    quiet,
) -> None:
    fid = quiet.layout().new_feature("feat/view")
    spec = quiet.layout().path("spec", fid, feature=fid)
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text("# v\n\n## Requirements\n\nR1. a\nR2. b\n")
    wt = quiet.space.root
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "draft")
    git(wt, "push", "-q", "origin", "HEAD:fr")
    git(wt, "fetch", "-q", "origin", "+refs/heads/fr:refs/remotes/origin/fr")
    spec.write_text("# v\n\n## Requirements\n\nR1. a\n")
    git(wt, "commit", "-qam", "R2 is gone")
    found = origin_problems([f"spec:{fid}#R2"], quiet.root)
    assert found.unread == [] and "lists no R2 (it lists R1)" in found.invalid[0]


def test_a_checkout_behind_the_default_branch_is_said_and_never_refused(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    git(root, "branch", "feat/behind")
    (root / SPEC).parent.mkdir(parents=True)
    (root / SPEC).write_text("# w\n\n## Requirements\n\nR1. It shows.\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "their spec")
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "feat/behind")
    found = origin_problems(["spec:2026-12-01-w#R1"], root)
    assert found.invalid == [] and "merge the default branch" in found.unread[0]
    git(root, "merge", "-q", "main")
    assert origin_problems(["spec:2026-12-01-x#R1"], root).invalid


def test_a_default_branch_that_was_never_fetched_is_said_and_never_refused(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    for ref in git(root, "for-each-ref", "--format=%(refname)", "refs/remotes").split():
        git(root, "update-ref", "--no-deref", "-d", ref)
    found = origin_problems(["spec:2026-12-01-x#R1"], root)
    assert found.invalid == [] and "cannot tell the default branch" in found.unread[0]


def test_a_run_that_is_behind_still_refuses_a_requirement_its_own_spec_lacks(
    tmp_path: Path,
) -> None:
    root = _at_brainstorm(tmp_path)
    git(root, "init", "-q", "--bare", str(tmp_path / "hub.git"))
    if "origin" in git(root, "remote").split():
        git(root, "remote", "remove", "origin")
    git(root, "remote", "add", "origin", str(tmp_path / "hub.git"))
    ahead = git(root, "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "theirs").strip()
    git(root, "update-ref", "refs/remotes/origin/main", ahead)
    out, before = _resolve(root, "spec:2026-12-01-w#R9")
    assert out.exit_code == 2 and "lists no R9" in " ".join(out.output.split()), out.output
    assert snapshot(root) == before
    out, _ = _resolve(root, "spec:2026-12-01-x#R1")
    assert out.exit_code == 0, out.output
    assert "origin not checked" in " ".join(out.output.split())


def test_a_path_origin_is_left_to_the_check(tmp_path: Path) -> None:
    refs = [
        "elsewhere:docs/x.md#R1",
        f"work:{ARTIFACT_ROOT}/journals/specs/written-by-this-step.md",
    ]
    found = origin_problems(refs, make_repo(tmp_path))
    assert (found.invalid, found.unread) == ([], [])


def test_a_quiet_spec_written_in_the_same_step_resolves_before_it_is_committed(quiet) -> None:
    fid = quiet.layout().new_feature("feat/view")
    spec = quiet.layout().path("spec", fid, feature=fid)
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text("# view\n\n## Requirements\n\nR1. It shows.\n")
    refs = [f"spec:{fid}#R1", f"spec:{fid}#R2", "spec:2026-12-veiw#R1"]
    found = origin_problems(refs, quiet.root)
    assert found.unread == []
    assert [p.partition(": ")[0] for p in found.invalid] == refs[1:]
