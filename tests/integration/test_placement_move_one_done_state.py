"""`fr placement move` into quiet and stealth leaves one representation of done (spec
2026-12-09-epics-off-repo R11, R12, R13, R15).

Epics, live or archived, land in the shared epic root at their live paths, in one commit
that belongs to no feature, with a closed record for each archived epic; the README is
written at the top of the placement branch.

Archived artifacts (below `implemented/`, or the legacy `archived-plans/`) land at their
live paths in their feature root, and a feature whose archivable files all came from an
archived path is closed out by a `closeout: true` record; archived audits keep their
path. The destination validates, skipping the closed-out roots (R13).

Every repo is a local sandbox with a bare origin (and a bare tracking repo for stealth);
nothing reaches a network or a forge, and git is never mocked.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml
from fr.artifacts import paths
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.validate import validate_repo
from fr.cli import app
from fr.epic.create import new_epic_text
from fr.epic.root import CLOSED_FILE, parse_closed
from fr.journal.model import journal_header
from fr.placement import move, stealth
from fr.placement.merged import parse_cache
from fr.placement.readme import README_TEXT
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.stealth_repo import make_tracking
from tests.unit.test_placement_move import (
    SPEC_A,
    SPEC_B,
    _fragment,
    _home,
    _land,
    _merge,
    _origin,
    _row,
    _run,
    break_copy,
)

__all__ = ["_home"]

SPEC_G = "2026-01-03-gamma"
AUDIT = "2026-01-04-audit.md"
LIVE_EPIC = "live-epic"
OLD_EPIC = "old-epic"


def _epic_text(title: str) -> str:
    from fr.artifacts.registry import ARTIFACT_KINDS

    return new_epic_text(title, ARTIFACT_KINDS["epic"].current_version)


# (kind, rest) -> text: a live epic and an archived one, each with its journal.
EPICS = {
    ("epic", f"{LIVE_EPIC}.md"): _epic_text("Live epic"),
    ("journal-epics", f"{LIVE_EPIC}.md"): journal_header(LIVE_EPIC),
    ("epic-archived", f"{OLD_EPIC}.md"): _epic_text("Old epic"),
    ("journal-archived-epics", f"{OLD_EPIC}.md"): journal_header(OLD_EPIC),
}
EPIC_LIVE_OF = {
    "epic": "epic",
    "journal-epics": "journal-epics",
    "epic-archived": "epic",
    "journal-archived-epics": "journal-epics",
}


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
    `archived-plans/` plan, an archived audit, and a live and an archived epic."""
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
    _merge(root, "chore/epics", {_live(kind, rest): text for (kind, rest), text in EPICS.items()})
    git(root, "fetch", "-q", "origin")
    return root


def _closed_out(text: str) -> bool:
    records, notice = parse_cache(text)
    assert notice is None, notice
    return any(r.closeout for r in records)


Show = Callable[[str], str]


def _join(base: str, rel: str) -> str:
    return f"{base}/{rel}" if base else rel


def _place(fid: str) -> str:
    month, name = fid[:7], fid[8:]
    return f"features/{month}/{name}"


ALPHA, BETA, GAMMA = _place("2026-01-alpha"), _place("2026-01-beta"), _place("2026-01-gamma")
ALPHA_AT = {
    "spec-archived": "spec.md",
    "plan-archived": "plans/alpha/_meta.yaml",
    "journal-archived-specs": "spec-journal.md",
    "journal-archived-plans": "plans/alpha/journal.md",
}


def _check_destination(listed: list[str], show: Show, base: str) -> None:
    """The layout every destination shares, *base* the placement's top directory in the
    branch's tree (empty under quiet, `<target-dir>` under stealth)."""
    a, b, g = (_join(base, x) for x in (ALPHA, BETA, GAMMA))
    # this cursor names neither spec nor plan, so its run is a feature of its own, with its
    # usage file beside it
    (run,) = [p for p in listed if p.endswith("/runs/r-alpha/run.yaml")]
    own = run.removesuffix("/runs/r-alpha/run.yaml")
    assert own not in (a, b, g) and f"{own}/runs/r-alpha/usage.yaml" in listed
    assert _closed_out(show(f"{own}/after-merge/merged.yaml"))
    for (kind, rest), text in ARCHIVED_ALPHA.items():
        if kind not in ALPHA_AT:
            continue
        assert f"{a}/{ALPHA_AT[kind]}" in listed, (kind, rest)
        if kind in ("spec-archived", "journal-archived-specs"):
            # what it says came along, at this fr's version (the copy migrates it)
            assert show(f"{a}/{ALPHA_AT[kind]}").endswith(text.split("\n", 1)[0] + "\n")
    assert f"{a}/acceptance.yaml" in listed
    assert f"{g}/plans/gamma/_meta.yaml" in listed
    # nothing at a path of the product, archived or live, and no directory made up for it
    assert not [p for p in listed if "/docs/" in f"/{p}" or "archive" in p or "moved" in p]
    assert f"{_join(base, 'repo')}/audits/{AUDIT}" in listed
    # one representation of done: closeout: true on the archived features alone
    assert _closed_out(show(f"{a}/after-merge/merged.yaml"))
    assert _closed_out(show(f"{g}/after-merge/merged.yaml"))
    assert not _closed_out(show(f"{b}/after-merge/merged.yaml"))
    _check_epics(listed, show, base)


def _check_epics(listed: list[str], show: Show, base: str) -> None:
    """R11, R15: both epics and their journals in the epic root, which holds no feature
    bookkeeping; one closed record, for the archived epic; the README."""
    epics = _join(base, paths.EPIC_ROOT_DIR)
    at = {"epic": "epic.md", "journal-epics": "journal.md"}
    wanted = set()
    for (kind, rest), text in EPICS.items():
        name = f"{epics}/{rest.removesuffix('.md')}/{at[EPIC_LIVE_OF[kind]]}"
        assert show(name) == text, (kind, rest)
        wanted.add(name)
    closed = f"{epics}/{OLD_EPIC}/closed.yaml"
    assert {p for p in listed if p.startswith(f"{epics}/")} == wanted | {closed}
    assert "closed" in show(closed)
    assert show(_join(base, paths.README_FILE)) == README_TEXT


def _check_removal(root: Path, to: str) -> None:
    removal = f"chore/fr-placement-move-to-{to}"
    gone = git(_origin(root), "ls-tree", "-r", "--name-only", removal).splitlines()
    assert not [p for p in gone if paths.placement_bound(p)], gone


def test_move_to_quiet_puts_archived_artifacts_at_live_paths_closed_out(tmp_path: Path) -> None:
    root = repo_with_history(tmp_path)
    _run(root, "quiet")
    origin = _origin(root)
    listed = git(origin, "ls-tree", "-r", "--name-only", "fr").splitlines()
    _check_destination(listed, lambda rel: git(origin, "show", f"fr:{rel}"), "")
    _check_removal(root, "quiet")
    # the closed record is dated by the default ref's newest commit touching the epic
    archived = _live("epic-archived", f"{OLD_EPIC}.md")
    when = git(root, "log", "--first-parent", "-1", "--format=%cI", "origin/main", "--", archived)
    at = f"fr:{paths.EPIC_ROOT_DIR}/{OLD_EPIC}/{CLOSED_FILE}"
    closed = parse_closed(git(origin, "show", at), "x")
    assert closed == {OLD_EPIC: when.strip()}
    # the epics and the README belong to no feature: no commit that writes one writes a feature,
    # so none of them moves a feature's freeze
    log = git(origin, "log", "--format=%x00", "--name-only", "fr").split("\x00")[1:]
    commits = [[n for n in block.split("\n") if n.strip()] for block in log]
    epics = [c for c in commits if any(n.startswith(f"{paths.EPIC_ROOT_DIR}/") for n in c)]
    readme = [c for c in commits if paths.README_FILE in c]
    assert epics and readme
    for names in (*epics, *readme):
        assert not [n for n in names if n.startswith(f"{paths.FEATURES_DIR}/")], names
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
    _check_destination(
        listed, lambda rel: git(bare, "show", f"main:{rel}"), stealth.target_dir(root)
    )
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
    text = git(_origin(root), "show", f"fr:{ALPHA}/after-merge/merged.yaml")
    doc = yaml.safe_load(text)
    assert isinstance(doc, list) and doc[-1]["closeout"] is True


def _cli(root: Path, *args: str) -> str:
    cwd = Path.cwd()
    os.chdir(root)
    try:
        result = CliRunner().invoke(app, list(args), env={**os.environ, "FR_REPO_ROOT": str(root)})
    finally:
        os.chdir(cwd)
    assert result.exit_code == 0, result.output
    return result.output


def test_the_epic_verbs_read_the_moved_epic_root(tmp_path: Path) -> None:
    root = repo_with_history(tmp_path)
    _run(root, "quiet")
    _land(root, "chore/fr-placement-move-to-quiet")
    git(root, "checkout", "-q", "-b", "feat/after")
    assert not (root / _live("epic", f"{LIVE_EPIC}.md")).exists()
    _cli(root, "epic", "status", LIVE_EPIC, "--offline")
    checked = _cli(root, "epic", "check", "--offline")
    # the archived epic is closed (closed.yaml), so a check of every epic skips it (R8)
    assert LIVE_EPIC in checked and OLD_EPIC not in checked, checked


def test_a_rerun_replaces_an_older_readme(tmp_path: Path) -> None:
    root = repo_with_history(tmp_path)
    origin = _origin(root)
    seed = tmp_path / "fr-seed"
    git(tmp_path, "init", "-q", "-b", "fr", str(seed))
    git(seed, "config", "user.name", "t")
    git(seed, "config", "user.email", "t@example.invalid")
    (seed / paths.README_FILE).write_text("an older README\n")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "an older README")
    git(seed, "push", "-q", str(origin), "fr:fr")
    _run(root, "quiet")
    assert git(origin, "show", f"fr:{paths.README_FILE}") == README_TEXT


def test_verify_refuses_when_an_epic_file_is_missing_in_the_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = repo_with_history(tmp_path)
    gone = f"{paths.EPIC_ROOT_DIR}/{LIVE_EPIC}/epic.md"
    break_copy(monkeypatch, lambda at: (at / gone).unlink())
    with pytest.raises(move.MoveError, match="verify refused") as e:
        _run(root, "quiet")
    assert LIVE_EPIC in str(e.value)
    assert not git(_origin(root), "branch", "--list", "fr").strip()


# --- review p2-r1: a move out of quiet never drops the epic root ---------------------------


@pytest.mark.parametrize("to", [paths.REPO, paths.STEALTH])
def test_a_move_out_of_quiet_refuses_while_fr_holds_an_epic_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, to: str
) -> None:
    from tests.unit.test_placement_move_push_gate import FakePrompt

    monkeypatch.setattr(move, "_prompt", lambda: FakePrompt())
    root = repo_with_history(tmp_path)
    _run(root, "quiet")
    _land(root, "chore/fr-placement-move-to-quiet")
    origin = _origin(root)
    fr_before = git(origin, "rev-parse", "fr").strip()
    kw = {"tracking": f"{make_tracking(tmp_path)}@main"} if to == paths.STEALTH else {}

    with pytest.raises(move.MoveError) as e:
        _run(root, to, **kw)

    assert f"{paths.EPIC_ROOT_DIR}/" in str(e.value) and "epic" in str(e.value)
    assert not move.state_path(root).exists()  # nothing in progress
    assert git(origin, "rev-parse", "fr").strip() == fr_before
    assert not git(origin, "branch", "--list", f"chore/fr-placement-move-to-{to}").strip()
    if to == paths.STEALTH:
        bare = Path(kw["tracking"].rsplit("@", 1)[0])
        assert paths.FEATURES_DIR not in git(bare, "ls-tree", "-r", "--name-only", "main")


# --- review p2-r3: an epic-root collision refuses before any write -------------------------


@pytest.mark.parametrize("to", [paths.QUIET, paths.STEALTH])
def test_two_epic_files_mapping_to_one_live_path_refuse_before_any_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, to: str
) -> None:
    from tests.unit.test_placement_move_push_gate import FakePrompt

    monkeypatch.setattr(move, "_prompt", lambda: FakePrompt())
    root = make_repo(tmp_path)
    _merge(root, "feat/beta", {_live("spec", f"{SPEC_B}-design.md"): _spec_text()})
    one = _live("epic", f"{LIVE_EPIC}.md")
    two = _live("epic-archived", f"{LIVE_EPIC}.md")
    _merge(root, "chore/epics", {one: _epic_text("Live"), two: _epic_text("Older")})
    git(root, "fetch", "-q", "origin")
    bare = make_tracking(tmp_path)
    kw = {"tracking": f"{bare}@main"} if to == paths.STEALTH else {}
    tracking_before = git(bare, "rev-parse", "main").strip()

    with pytest.raises(move.MoveError) as e:
        _run(root, to, **kw)

    assert one in str(e.value) and two in str(e.value)
    assert not git(_origin(root), "branch", "--list", "fr").strip()
    assert not git(root, "branch", "--list", "fr").strip()
    assert git(bare, "rev-parse", "main").strip() == tracking_before
