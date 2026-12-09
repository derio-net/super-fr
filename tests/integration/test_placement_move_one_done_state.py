"""`fr placement move` into quiet and stealth leaves one representation of done (spec
2026-12-09-epics-off-repo R11, R12, R13, R15).

Archived artifacts (below `implemented/`, or the legacy `archived-plans/`) land at their
live paths in their feature root, and a feature whose archivable files all came from an
archived path is closed out by a `closeout: true` record; archived audits keep their
path. The destination validates, skipping the closed-out roots (R13).

Every repo is a local sandbox with a bare origin (and a bare tracking repo for stealth);
nothing reaches a network or a forge, and git is never mocked.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.artifacts import paths
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.validate import validate_repo
from fr.placement import move, stealth
from fr.placement.merged import parse_cache

from tests.unit.settings_repo import git, make_repo
from tests.unit.stealth_repo import make_tracking
from tests.unit.test_placement_move import (
    SPEC_A,
    SPEC_B,
    _fragment,
    _home,
    _merge,
    _origin,
    _row,
    _run,
)

__all__ = ["_home"]

SPEC_G = "2026-01-03-gamma"
AUDIT = "2026-01-04-audit.md"


def _live(kind: str, rest: str) -> str:
    return f"{KIND_DIRS[kind]}/{rest}"


def _spec_text() -> str:
    from fr.artifacts.registry import ARTIFACT_KINDS

    return f"---\nfr_schema: {ARTIFACT_KINDS['spec'].current_version}\n---\n# beta\n"


# The archived feature's files: (archived kind, rest) -> its live kind. Its plan is
# stamped below the current plan version, so validating it at its live path would fail
# unless the closed-out root is frozen (R13).
ARCHIVED_ALPHA = {
    ("spec-archived", f"{SPEC_A}-design.md"): "# alpha\n",
    ("plan-archived", f"{SPEC_A}/_meta.yaml"): (
        f"schema_version: 2\nplan: {SPEC_A}\nspec: {SPEC_A}-design.md\n"
    ),
    ("journal-archived-specs", f"{SPEC_A}.md"): "# Journal: alpha spec\n",
    ("journal-archived-plans", f"{SPEC_A}.md"): "# Journal: alpha plan\n",
    ("run-archived", "r-alpha.yaml"): "run: r-alpha\nbranch: feat/alpha\n",
    ("usage-archived", "r-alpha.yaml"): "run: r-alpha\n",
}
LIVE_OF = {
    "spec-archived": "spec",
    "plan-archived": "plan",
    "journal-archived-specs": "journal-specs",
    "journal-archived-plans": "journal-plans",
    "run-archived": "run",
    "usage-archived": "usage",
}


def repo_with_history(tmp_path: Path) -> Path:
    """A repo-placement repo: alpha archived (spec, plan, both journals, run, usage, and
    its fragment at its live path), beta live (spec and fragment), gamma a legacy
    `archived-plans/` plan, and an archived audit."""
    root = make_repo(tmp_path)
    alpha = {_live(kind, rest): text for (kind, rest), text in ARCHIVED_ALPHA.items()}
    alpha[_live("acceptance-fragment", f"{SPEC_A}.yaml")] = _fragment(
        SPEC_A, [_row("alpha-spins")], []
    )
    _merge(root, "feat/alpha", alpha)
    _merge(
        root,
        "feat/beta",
        {
            _live("spec", f"{SPEC_B}-design.md"): _spec_text(),
            _live("acceptance-fragment", f"{SPEC_B}.yaml"): _fragment(SPEC_B, [], []),
        },
    )
    _merge(
        root,
        "feat/gamma",
        {
            _live(
                "plan-legacy-archived", f"{SPEC_G}/_meta.yaml"
            ): f"schema_version: 2\nplan: {SPEC_G}\n"
        },
    )
    _merge(root, "chore/audit", {_live("audit-archived", AUDIT): "# an audit\n"})
    git(root, "fetch", "-q", "origin")
    return root


def _closed_out(text: str) -> bool:
    records, notice = parse_cache(text)
    assert notice is None, notice
    return any(r.closeout for r in records)


def _check_destination(listed: list[str], show, top: str) -> None:  # type: ignore[no-untyped-def]
    """The layout every destination shares, *top* the features directory's path."""
    a = f"{top}/moved__{SPEC_A}"
    for (kind, rest), _ in ARCHIVED_ALPHA.items():
        owner = f"{top}/feat__alpha" if kind in ("run-archived", "usage-archived") else a
        assert f"{owner}/{_live(LIVE_OF[kind], rest)}" in listed, (kind, rest)
    assert f"{a}/{_live('acceptance-fragment', f'{SPEC_A}.yaml')}" in listed
    assert f"{top}/moved__{SPEC_G}/{_live('plan', f'{SPEC_G}/_meta.yaml')}" in listed
    # nothing at an archived path, but the audit, which has no live kind
    archive = KIND_DIRS["archive"]
    held = [
        p for p in listed if f"/{archive}/" in p or f"/{KIND_DIRS['plan-legacy-archived']}/" in p
    ]
    assert held == [f"{top}/moved__repo/{_live('audit-archived', AUDIT)}"]
    # one representation of done: closeout: true on the archived features alone
    assert _closed_out(show(f"{a}/merged.yaml"))
    assert _closed_out(show(f"{top}/feat__alpha/merged.yaml"))
    assert _closed_out(show(f"{top}/moved__{SPEC_G}/merged.yaml"))
    assert not _closed_out(show(f"{top}/moved__{SPEC_B}/merged.yaml"))
    assert not _closed_out(show(f"{top}/moved__repo/merged.yaml"))


def _check_removal(root: Path, to: str) -> None:
    removal = f"chore/fr-placement-move-to-{to}"
    gone = git(_origin(root), "ls-tree", "-r", "--name-only", removal).splitlines()
    assert not [p for p in gone if paths.placement_bound(p)], gone


def test_move_to_quiet_puts_archived_artifacts_at_live_paths_closed_out(tmp_path: Path) -> None:
    root = repo_with_history(tmp_path)
    _run(root, "quiet")
    origin = _origin(root)
    listed = git(origin, "ls-tree", "-r", "--name-only", "fr").splitlines()
    _check_destination(listed, lambda rel: git(origin, "show", f"fr:{rel}"), paths.FEATURES_DIR)
    _check_removal(root, "quiet")
    # the destination validates: the closed-out roots are frozen history (R13)
    report = validate_repo(root)
    assert not report.issues, [(i.path, i.message) for i in report.issues]


def test_move_to_stealth_puts_archived_artifacts_at_live_paths_closed_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_placement_move_push_gate import FakePrompt

    monkeypatch.setattr(move, "_prompt", lambda: FakePrompt())
    root = repo_with_history(tmp_path)
    bare = make_tracking(tmp_path)
    _run(root, "stealth", tracking=f"{bare}@main")
    listed = git(bare, "ls-tree", "-r", "--name-only", "main").splitlines()
    top = f"{stealth.target_dir(root)}/{paths.FEATURES_DIR}"
    _check_destination(listed, lambda rel: git(bare, "show", f"main:{rel}"), top)
    _check_removal(root, "stealth")


def test_two_archived_files_mapping_to_one_live_path_refuse_before_any_commit(
    tmp_path: Path,
) -> None:
    root = make_repo(tmp_path)
    one = _live("spec-archived", f"{SPEC_A}-design.md")
    two = _live("spec-legacy-archived", f"{SPEC_A}-design.md")
    _merge(root, "feat/alpha", {one: "# alpha\n", two: "# alpha, older\n"})
    git(root, "fetch", "-q", "origin")
    with pytest.raises(move.MoveError) as e:
        _run(root, "quiet")
    assert one in str(e.value) and two in str(e.value)
    assert not git(_origin(root), "branch", "--list", "fr").strip()


def test_the_closed_out_record_is_a_parseable_merged_list(tmp_path: Path) -> None:
    root = repo_with_history(tmp_path)
    _run(root, "quiet")
    text = git(_origin(root), "show", f"fr:{paths.FEATURES_DIR}/moved__{SPEC_A}/merged.yaml")
    doc = yaml.safe_load(text)
    assert isinstance(doc, list) and doc[-1]["closeout"] is True
