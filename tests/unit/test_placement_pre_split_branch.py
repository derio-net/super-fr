"""`fr placement migrate-branch` of a branch from before the acceptance split (gh#2178): it holds
the single-file matrix, tracked reports or the old profiles file, in a repo that went quiet."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fragment import parse_fragment
from fr.artifacts.paths import OLD_ARTIFACT_ROOT
from fr.config import change
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.marker import marker_at
from fr.placement import drift, pre_split, quiet
from fr.settings import SettingsError

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_drift import _home, _switch_to  # noqa: F401
from tests.unit.test_placement_quiet import QUIET

MATRIX = "docs/acceptance/matrix.yaml"
REPORT = "docs/acceptance/report_local.html"
SPEC = f"{OLD_ARTIFACT_ROOT}/specs/2026-02-01-live-design.md"
PROFILES = ".devcontainer/fr-profiles.yaml"
PROFILES_TEXT = (
    "schema_version: 2\nprofiles:\n  dev:\n    purpose: old\n    secrets: []\ndefault: dev\n"
    "forge:\n  type: github\n"
)
WALK = {
    "strategy": "live", "harness": "claude", "model": "m", "outcome": "pass",
    "at": "2026-02-02", "evidence": "walked: \u00e9 #1",
}  # fmt: skip


def _row(rid: str, spec: str = "2026-02-01-live", **over: Any) -> dict[str, Any]:
    return {
        "id": rid,
        "capability": f"capability {rid}",
        "acceptance": f"acceptance {rid}",
        "origin": [f"widgets:{OLD_ARTIFACT_ROOT}/specs/{spec}-design.md"],
        "levels": {"unit": ["widgets:tests/test_x.py#test_a"]},
        "status": "ci",
        "notes": f"note {rid}",
        **over,
    }


def _matrix(*rows: dict[str, Any], version: int = 5) -> str:
    return yaml.safe_dump(
        {"schema_version": version, "org": "derio-net", "repo": "widgets", "rows": list(rows)},
        sort_keys=False,
    )


def _put(root: Path, files: dict[str, str], message: str) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)


def _merged_on_fr(root: Path, rows: str, *, late: bool = False) -> None:
    """The rows the repo had when it moved, as a merged feature of `fr`: written there before
    the merge, or, *late*, after it, so that nobody can say what merged."""
    fr = quiet.ensure_worktree(root)
    head = git(root, "rev-parse", "origin/main").strip()
    merged = int(git(root, "show", "-s", "--format=%ct", head))
    claim = {
        "fr_schema": 1,
        "branch": "feat/old",
        "base": git(root, "rev-parse", "origin/main~1").strip(),
        "heads": [head],
    }
    top = "features/2026-01/old"
    for rel, text in (
        (f"{top}/feature.yaml", yaml.safe_dump(claim)),
        (f"{top}/acceptance.yaml", rows),
    ):
        (fr / rel).parent.mkdir(parents=True, exist_ok=True)
        (fr / rel).write_text(text)
    git(fr, "add", "-A")
    when = f"@{merged + (60 if late else -60)} +0000"
    done = subprocess.run(
        ["git", "commit", "-qm", "chore(fr): old feature"], cwd=fr, check=False,
        env={**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when},
    )  # fmt: skip
    assert done.returncode == 0
    git(fr, "push", "-q", "origin", "fr")
    git(root, "fetch", "-q", "origin", quiet.FETCH_REFSPEC)


def _branch(
    tmp_path: Path, wip: dict[str, str], *, base: dict[str, str] | None = None,
    merged: str | None = None, late: bool = False, config: dict[str, str] | None = None,
) -> tuple[Path, Path]:  # fmt: skip
    """(the bare origin, the workspace of feat/live, cut before the repo went quiet)."""
    root = make_repo(tmp_path)
    if base:
        _put(root, base, "base")
        git(root, "push", "-q", "origin", "main")
        git(root, "fetch", "-q", "origin")
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/live").worktree
    _put(ws, wip, "wip")
    _switch_to(root, QUIET)
    quiet.ensure_config_branch(root)
    for rel, text in (config or {}).items():
        quiet.write_branch_file(
            root, quiet.CONFIG_BRANCH, quiet.paths.SWITCH_REF, rel, text, "chore(fr): config"
        )
    if merged is not None:
        _merged_on_fr(root, merged, late=late)
    return tmp_path / "origin.git", ws


def _on_fr(origin: Path) -> list[str]:
    return git(origin, "ls-tree", "-r", "--name-only", "fr").split()


def _fragment(origin: Path) -> Any:
    """The one fragment of feat/live, whatever month its feature is of."""
    [rel] = [p for p in _on_fr(origin) if p.endswith("/live/acceptance.yaml")]
    return parse_fragment(git(origin, "show", f"fr:{rel}"), source=rel)


def _state(origin: Path, ws: Path) -> tuple[Any, ...]:
    return (
        git(origin, "show-ref"), git(ws, "rev-parse", "HEAD"), git(ws, "status", "--porcelain"),
        git(quiet.ensure_worktree(ws), "rev-parse", "HEAD"), marker_at(ws),
    )  # fmt: skip


MERGED = """schema_version: {v}
feature: 2026-01-01-old
repo: derio-net/widgets
rows:
  - id: r0
    capability: capability r0
    acceptance: acceptance r0
    origin: ["spec:2026-01-01-old"]
    levels: {{unit: ["widgets:tests/test_x.py#test_a"]}}
    status: {status}
    notes: note r0
"""


def _merged(status: str = "ci") -> str:
    from fr.artifacts.registry import ARTIFACT_KINDS

    version = ARTIFACT_KINDS["acceptance-fragment"].current_version
    return MERGED.format(v=version, status=status)


OLD_ROW = _row("r0", "2026-01-01-old")


def test_every_row_walk_and_note_of_the_matrix_is_in_the_branchs_fragment(tmp_path: Path) -> None:
    rows = [
        _row("a", status="walked", notes="line one\nline: two # not a comment", walks=[WALK, WALK]),
        _row("b", "2026-02-03-other", verify="live", scenario="s", issues=["derio-net/widgets#1"]),
        _row("c", origin=["widgets:tests/test_x.py"]),
    ]
    origin, ws = _branch(tmp_path, {MATRIX: _matrix(*rows), REPORT: "<p/>", SPEC: "# live\n"})
    said: list[str] = []
    drift.migrate_branch(ws, emit=said.append)
    got = {r.id: r for r in _fragment(origin).rows}
    assert list(got) == ["a", "b", "c"]
    for row in rows:
        for field in ("capability", "acceptance", "status", "notes"):
            assert getattr(got[row["id"]], field) == row[field]
    assert [w.model_dump() for w in got["a"].walks] == [WALK, WALK]
    assert got["a"].origin == ("spec:2026-02-01-live",)
    assert (got["b"].verify, got["b"].scenario) == ("live", "s")
    assert got["b"].issues == ("derio-net/widgets#1",)
    assert git(ws, "diff", "--name-only", "origin/main", "HEAD") == ""
    assert not [p for p in _on_fr(origin) if "report" in p or "matrix" in p]
    assert any(REPORT in line for line in said)
    assert (marker_at(ws) or {})["placement"] == "quiet"


def test_a_matrix_of_an_earlier_version_is_brought_forward(tmp_path: Path) -> None:
    text = _matrix(_row("a", verify="post-merge"), version=3)
    origin, ws = _branch(tmp_path, {MATRIX: text})
    drift.migrate_branch(ws)
    assert _fragment(origin).rows[0].verify == "live"


def test_tracked_reports_alone_leave_the_branch(tmp_path: Path) -> None:
    origin, ws = _branch(tmp_path, {REPORT: "<p/>", "code.py": "x = 1\n"})
    drift.migrate_branch(ws)
    assert git(ws, "diff", "--name-only", "origin/main", "HEAD").split() == ["code.py"]
    assert git(origin, "rev-parse", "feat/live") == git(ws, "rev-parse", "HEAD")
    assert _on_fr(origin) == ["settings.yaml"]


def test_a_changed_row_amends_the_merged_one_and_an_unchanged_one_is_not_carried(
    tmp_path: Path,
) -> None:
    from fr.acceptance.fold import clear_fold_cache, effective

    edited = {
        **OLD_ROW, "status": "walked", "notes": "edited", "walks": [WALK, WALK],
        "acceptance": "reworded",
        "levels": {"unit": [], "int": ["widgets:tests/test_y.py"]},
    }  # fmt: skip
    base = {MATRIX: _matrix(OLD_ROW)}
    origin, ws = _branch(
        tmp_path, {MATRIX: _matrix(edited, _row("new"))}, base=base, merged=_merged()
    )
    drift.migrate_branch(ws)
    made = _fragment(origin)
    assert [r.id for r in made.rows] == ["new"]
    assert {a.row for a in made.amendments} == {"r0"}
    clear_fold_cache()
    folded = effective(ws)
    row = next(r for r in folded.matrix.rows if r.id == "r0")
    assert (row.status, row.notes, row.acceptance) == ("walked", "edited", "reworded")
    assert [w.model_dump() for w in row.walks] == [WALK, WALK]
    assert (row.levels["unit"], row.levels["int"]) == ((), ("widgets:tests/test_y.py",))
    assert not folded.stale_pending


@pytest.mark.parametrize("why", ["both changed", "origin changed", "unreadable"])
def test_a_refused_matrix_changes_nothing_anywhere(tmp_path: Path, why: str) -> None:
    edited = {**OLD_ROW, "notes": "edited"}
    if why == "origin changed":  # no amendment changes a merged row's origin
        edited = {**OLD_ROW, "origin": ["widgets:tests/test_x.py"]}
    text = "rows: [\n" if why == "unreadable" else _matrix(edited, _row("new"))
    origin, ws = _branch(
        tmp_path, {MATRIX: text, REPORT: "<p/>"}, base={MATRIX: _matrix(OLD_ROW)},
        merged=_merged("walk-owed" if why == "both changed" else "ci"),
    )  # fmt: skip
    before = _state(origin, ws)
    with pytest.raises(SettingsError, match="rolled back") as e:
        drift.migrate_branch(ws)
    said = "cannot be split" if why == "unreadable" else "disagree on 1 row(s)"
    assert said in str(e.value) and ("r0" in str(e.value)) is (why != "unreadable")
    assert _state(origin, ws) == before


def test_a_row_whose_merge_cannot_be_read_is_never_taken_for_a_new_one(tmp_path: Path) -> None:
    edited = {**OLD_ROW, "notes": "edited"}
    origin, ws = _branch(
        tmp_path, {MATRIX: _matrix(edited)}, base={MATRIX: _matrix(OLD_ROW)}, merged=_merged(),
        late=True,
    )  # fmt: skip
    before = _state(origin, ws)
    with pytest.raises(SettingsError, match="do not count as merged: r0"):
        drift.migrate_branch(ws)
    assert _state(origin, ws) == before


def test_a_row_of_the_branch_below_this_one_is_not_defined_twice(tmp_path: Path) -> None:
    origin, ws = _branch(tmp_path, {MATRIX: _matrix(_row("a"))})
    top = HostWorktreeTarget(ws).up(profile=None, branch="feat/top", base="feat/live").worktree
    _put(top, {MATRIX: _matrix(_row("a"), _row("b"))}, "stacked")
    drift.migrate_branch(ws)
    said: list[str] = []
    drift.migrate_branch(top, emit=said.append)
    [rel] = [p for p in _on_fr(origin) if p.endswith("/top/acceptance.yaml")]
    rows = parse_fragment(git(origin, "show", f"fr:{rel}"), source=rel).rows
    assert [r.id for r in rows] == ["b"]
    assert any("another feature" in line and "a (" in line for line in said)


def test_a_change_of_a_row_that_waits_for_a_gate_is_refused() -> None:
    """A status written now would take the walk back once the gate passes."""
    from types import SimpleNamespace

    from fr.acceptance.model import Row

    old = Row.model_validate({**OLD_ROW, "status": "walk-owed"})
    new = old.model_copy(update={"notes": "edited"})
    known: Any = SimpleNamespace(
        matrix=SimpleNamespace(rows=(old,)), retired=(), revisions={"r0": 1}, awaiting={}
    )
    assert pre_split._judge({"r0": new}, {"r0": old}, known, [], {})[1]
    known.awaiting = {"r0": ("a gate",)}
    with pytest.raises(SettingsError, match="r0"):
        pre_split._judge({"r0": new}, {"r0": old}, known, [], {})


@pytest.mark.parametrize("rows", ["rows: []\n", "", "rows:\namendments: []\n"])
def test_a_fragment_with_no_rows_yet_takes_the_matrixs(tmp_path: Path, rows: str) -> None:
    own = _merged().replace("2026-01-01-old", "2026-02-01-live").split("rows:")[0] + rows
    frag = "docs/acceptance/features/2026-02-01-live.yaml"
    origin, ws = _branch(tmp_path, {frag: own, MATRIX: _matrix(_row("a"), _row("b"))})
    drift.migrate_branch(ws)
    assert [r.id for r in _fragment(origin).rows] == ["a", "b"]


def test_a_changed_row_that_comes_again_is_known(tmp_path: Path) -> None:
    text = _matrix({**OLD_ROW, "status": "walked", "walks": [WALK]})
    origin, ws = _branch(
        tmp_path, {MATRIX: text}, base={MATRIX: _matrix(OLD_ROW)}, merged=_merged()
    )
    drift.migrate_branch(ws)
    once = _fragment(origin)
    _put(ws, {MATRIX: text}, "an older branch merged in")
    drift.migrate_branch(ws)
    assert _fragment(origin) == once
    assert git(ws, "diff", "--name-only", "origin/main", "HEAD") == ""


FRAG = "docs/acceptance/features/2026-02-01-live.yaml"


def _own(*rows: dict[str, Any]) -> str:
    """The branch's fragment with *rows*."""
    from fr.acceptance.edit import render_fragment
    from fr.acceptance.model import Row

    made = [Row.model_validate({**r, "origin": ["spec:2026-02-01-live"]}) for r in rows]
    return render_fragment("2026-02-01-live", "derio-net/widgets", made)


def _walked_on_fr(ws: Path, rid: str) -> None:
    """A walk recorded on *rid* in the feature's own fragment, as fr's commands write it."""
    from fr.acceptance.edit import replace_row
    from fr.acceptance.model import Walk
    from fr.git_policy import vouch

    fr = quiet.ensure_worktree(ws)
    [path] = fr.glob("features/*/live/acceptance.yaml")
    text = path.read_text()
    row = next(r for r in parse_fragment(text, source=str(path)).rows if r.id == rid)
    walked = row.model_copy(update={"status": "walked", "walks": (Walk.model_validate(WALK),)})
    path.write_text(replace_row(text, rid, walked))
    tip = vouch.fr_head(fr)
    git(fr, "commit", "-qam", "chore(fr): walk")
    vouch.made_since(fr, tip)


@pytest.mark.parametrize("beside", [{REPORT: "<p/>"}, {}, {MATRIX: _matrix(_row("new"))}])
def test_a_stale_fragment_adds_to_the_one_on_fr_and_takes_nothing(
    tmp_path: Path, beside: dict[str, str]
) -> None:
    origin, ws = _branch(tmp_path, {FRAG: _own(_row("mine")), MATRIX: _matrix(_row("new"))})
    drift.migrate_branch(ws)
    _walked_on_fr(ws, "mine")
    if beside.get(MATRIX) is None:
        _walked_on_fr(ws, "new")
    _put(ws, {FRAG: _own(_row("z")), **beside}, "an older branch merged in")
    drift.migrate_branch(ws)
    rows = {r.id: len(r.walks) for r in _fragment(origin).rows}
    assert rows == {"mine": 1, "new": 0 if MATRIX in beside else 1, "z": 0}


def test_a_row_the_branch_and_fr_say_otherwise_of_is_refused(tmp_path: Path) -> None:
    origin, ws = _branch(tmp_path, {FRAG: _own(_row("mine"))})
    drift.migrate_branch(ws)
    _walked_on_fr(ws, "mine")
    _put(ws, {FRAG: _own(_row("mine"))}, "an older branch merged in")
    before = _state(origin, ws)
    with pytest.raises(SettingsError, match="say other things of mine"):
        drift.migrate_branch(ws)
    assert _state(origin, ws) == before


def test_a_later_text_of_the_branchs_own_fragment_replaces_the_earlier(tmp_path: Path) -> None:
    origin, ws = _branch(tmp_path, {FRAG: _own(_row("mine"), _row("b"))})
    drift.migrate_branch(ws)
    _put(ws, {FRAG: _own(_row("mine", notes="edited"), _row("b"))}, "edit")
    drift.migrate_branch(ws)
    assert [r.notes for r in _fragment(origin).rows] == ["edited", "note b"]
    _put(ws, {FRAG: _own(_row("mine", notes="edited"))}, "an older one, without b")
    drift.migrate_branch(ws)
    assert [r.id for r in _fragment(origin).rows] == ["mine", "b"]


def test_an_older_text_that_comes_back_does_not_replace_the_newer(tmp_path: Path) -> None:
    first = _own(_row("mine", status="walk-owed", notes="old"))
    origin, ws = _branch(tmp_path, {FRAG: first})
    _put(ws, {FRAG: _own(_row("mine", notes="new", issues=["o/r#1"]))}, "edit")
    drift.migrate_branch(ws)
    _put(ws, {FRAG: first}, "an older branch merged in")
    before = _state(origin, ws)
    with pytest.raises(SettingsError, match="say other things of mine"):
        drift.migrate_branch(ws)
    assert _state(origin, ws) == before
    assert _fragment(origin).rows[0].notes == "new"


def test_amendments_are_compared_row_by_row() -> None:
    from fr.acceptance.edit import append_amendment
    from fr.acceptance.fragment import Reword

    at = "features/2026-02/live/acceptance.yaml"

    def text(*steps: tuple[str, int, str]) -> str:
        made = _own(_row("mine"))
        for rid, base, says in steps:
            step = Reword(row=rid, op="reword", base=base, acceptance=says, why="w")
            made = append_amendment(made, step)
        return made

    there = text(("r1", 0, "a"), ("r0", 0, "b"))
    made = pre_split._added(there, at, text(("r1", 0, "a"), ("r2", 0, "c"), ("r1", 1, "d")))
    steps = [(a.row, a.base) for a in parse_fragment(made, source=at).amendments]
    assert steps == [("r1", 0), ("r0", 0), ("r1", 1), ("r2", 0)]
    with pytest.raises(SettingsError, match="other things of r0"):
        pre_split._added(there, at, text(("r0", 0, "other")))


def test_a_changed_row_of_an_unmerged_feature_says_where_to_record_it(tmp_path: Path) -> None:
    _, ws = _branch(tmp_path, {MATRIX: _matrix(_row("a"))})
    top = HostWorktreeTarget(ws).up(profile=None, branch="feat/top", base="feat/live").worktree
    _put(top, {MATRIX: _matrix(_row("a", notes="edited"))}, "stacked")
    drift.migrate_branch(ws)
    with pytest.raises(SettingsError, match="in the workspace of that feature"):
        drift.migrate_branch(top)


def test_an_amendment_the_fragment_had_is_never_lost(tmp_path: Path) -> None:
    flow = "{row: r0, op: reword, base: 0, acceptance: x, why: y}"
    own = _merged().replace("2026-01-01-old", "2026-02-01-live").split("rows:")[0]
    edited = {**_row("r1", "2026-01-01-old"), "notes": "edited"}
    start = _row("r1", "2026-01-01-old")
    both = _merged() + _merged().split("rows:\n")[1].replace("r0", "r1")
    origin, ws = _branch(
        tmp_path,
        {
            "docs/acceptance/features/2026-02-01-live.yaml": f"{own}amendments: [{flow}]\n",
            MATRIX: _matrix(edited),
        },
        base={MATRIX: _matrix(start)},
        merged=both,
    )
    before = _state(origin, ws)
    with pytest.raises(SettingsError, match="does not read back|cannot be added"):
        drift.migrate_branch(ws)
    assert _state(origin, ws) == before


def test_a_strategy_of_the_repository_is_known_to_an_earlier_matrix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts import matrix_fragments, matrix_status_split

    asked: list[Path | None] = []

    def split(walked: bool, verify: str | None, root: Path | None) -> str:
        asked.append(root)
        return "walk-owed"

    monkeypatch.setattr(matrix_status_split, "split_status", split)
    text = matrix_fragments.v5_text(
        _matrix(_row("a", status="skipped", verify="mine"), version=4), tmp_path
    )
    assert asked == [tmp_path]
    assert yaml.safe_load(text)["rows"][0]["status"] == "walk-owed"


def test_an_unreadable_base_matrix_does_not_stop_the_branchs(tmp_path: Path) -> None:
    origin, ws = _branch(tmp_path, {MATRIX: _matrix(_row("a"))}, base={MATRIX: "rows: [\n"})
    said: list[str] = []
    drift.migrate_branch(ws, emit=said.append)
    assert [r.id for r in _fragment(origin).rows] == ["a"]
    assert any("started from cannot be read" in line for line in said)


def test_a_matrix_of_another_repository_is_refused(tmp_path: Path) -> None:
    text = _matrix(OLD_ROW, _row("a")).replace("repo: widgets", "repo: gadgets")
    origin, ws = _branch(
        tmp_path, {MATRIX: text}, base={MATRIX: _matrix(OLD_ROW)}, merged=_merged()
    )
    before = _state(origin, ws)
    with pytest.raises(SettingsError, match="derio-net/gadgets.*derio-net/widgets"):
        drift.migrate_branch(ws)
    assert _state(origin, ws) == before


def test_a_refusal_names_only_what_works_in_a_drifted_workspace(tmp_path: Path) -> None:
    text = _matrix(_row("a", status="skipped", verify="nowhere"), version=4)
    _, ws = _branch(tmp_path, {MATRIX: text})
    with pytest.raises(SettingsError) as e:
        drift.migrate_branch(ws)
    assert "nowhere" in str(e.value)
    assert "fr migrate artifacts" not in str(e.value) and "fr-matrix-" not in str(e.value)


def test_a_push_that_is_refused_announces_nothing(tmp_path: Path) -> None:
    origin, ws = _branch(tmp_path, {MATRIX: _matrix(_row("a"))})
    hook = origin / "hooks/pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    said: list[str] = []
    with pytest.raises(SettingsError, match="rolled back"):
        drift.migrate_branch(ws, emit=said.append)
    assert said == []


def test_a_branch_with_a_fragment_too_gets_the_matrixs_rows_in_it(tmp_path: Path) -> None:
    from fr.artifacts.registry import ARTIFACT_KINDS

    version = ARTIFACT_KINDS["acceptance-fragment"].current_version
    own = _merged().replace("2026-01-01-old", "2026-02-01-live").replace("r0", "mine")
    assert f"schema_version: {version}" in own
    frag = "docs/acceptance/features/2026-02-01-live.yaml"
    origin, ws = _branch(tmp_path, {frag: own, MATRIX: _matrix(_row("mine"), _row("new"))})
    drift.migrate_branch(ws)
    assert [r.id for r in _fragment(origin).rows] == ["mine", "new"]


def test_a_matrix_that_comes_later_adds_to_the_feature_the_branch_has(tmp_path: Path) -> None:
    origin, ws = _branch(tmp_path, {MATRIX: _matrix(_row("a"))})
    drift.migrate_branch(ws)
    _put(ws, {MATRIX: _matrix(_row("a"), _row("later"))}, "an older branch merged in")
    drift.migrate_branch(ws)
    assert [r.id for r in _fragment(origin).rows] == ["a", "later"]
    assert git(ws, "diff", "--name-only", "origin/main", "HEAD") == ""


# --- the old profiles file ----------------------------------------------------------------------


NEW_PROFILES = ".fr/profiles.yaml"


def _v3(text: str) -> str:
    return text.replace("schema_version: 2", "schema_version: 3")


@pytest.fixture
def proposed(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    heads: list[str] = []

    def opened(product: object, remote: str, head: str, base: str, title: str, body: str) -> str:
        assert base == "fr-config"
        heads.append(head)
        return "https://example.com/pr/1"

    monkeypatch.setattr(change, "open_pr", opened)
    monkeypatch.setattr(change, "prs_for_head", lambda product, remote, head: [])
    return heads


def test_a_changed_profiles_file_is_proposed_then_leaves_the_branch(
    tmp_path: Path, proposed: list[str]
) -> None:
    mine = PROFILES_TEXT.replace("old", "new")
    origin, ws = _branch(
        tmp_path, {PROFILES: mine, MATRIX: _matrix(_row("a"))}, base={PROFILES: PROFILES_TEXT},
        config={NEW_PROFILES: _v3(PROFILES_TEXT)},
    )  # fmt: skip
    said: list[str] = []
    drift.migrate_branch(ws, emit=said.append)
    assert [r.id for r in _fragment(origin).rows] == ["a"]
    assert git(origin, "show", f"{proposed[0]}:{NEW_PROFILES}") == _v3(mine)
    assert git(origin, "show", f"fr-config:{NEW_PROFILES}") == _v3(PROFILES_TEXT)
    assert (ws / PROFILES).read_text() == mine
    assert any("https://example.com/pr/1" in line for line in said)
    git(origin, "update-ref", "refs/heads/fr-config", f"refs/heads/{proposed[0]}")  # it merges
    drift.migrate_branch(ws)
    assert git(ws, "diff", "--name-only", "origin/main", "HEAD") == ""
    assert git(origin, "rev-parse", "feat/live") == git(ws, "rev-parse", "HEAD")


def test_a_profiles_file_changed_on_both_sides_refuses_before_anything(
    tmp_path: Path, proposed: list[str]
) -> None:
    origin, ws = _branch(
        tmp_path, {PROFILES: PROFILES_TEXT.replace("old", "new"), MATRIX: _matrix(_row("a"))},
        base={PROFILES: PROFILES_TEXT},
        config={NEW_PROFILES: _v3(PROFILES_TEXT).replace("old", "theirs")},
    )  # fmt: skip
    before = _state(origin, ws)
    with pytest.raises(SettingsError, match="will not choose"):
        drift.migrate_branch(ws)
    assert _state(origin, ws) == before
    assert proposed == []


def test_a_pending_push_is_finished_before_the_profiles_are_judged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, proposed: list[str]
) -> None:
    """A refusal's remedy is a commit, and a commit would strand the pending pair."""
    mine = PROFILES_TEXT.replace("old", "new")
    origin, ws = _branch(
        tmp_path, {PROFILES: mine, MATRIX: _matrix(_row("a"))}, base={PROFILES: PROFILES_TEXT},
        config={NEW_PROFILES: _v3(PROFILES_TEXT)},
    )  # fmt: skip
    from fr.git_policy.push import CarryPush, PushRefusedError

    def lost(self: CarryPush, *args: Any, **kwargs: Any) -> None:
        raise PushRefusedError("no reply")

    hook = origin / "hooks/pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    with monkeypatch.context() as patch:
        patch.setattr(CarryPush, "observe", lost)
        notes: list[str] = []
        with pytest.raises(SettingsError, match="uncertain"):
            drift.migrate_branch(ws, emit=notes.append)
        assert any("1 row(s) this branch added" in line for line in notes)  # the carry is kept
    hook.unlink()
    quiet.write_branch_file(
        ws, quiet.CONFIG_BRANCH, quiet.paths.SWITCH_REF, NEW_PROFILES,
        _v3(PROFILES_TEXT).replace("old", "theirs"), "chore(fr): config",
    )  # fmt: skip
    said: list[str] = []
    drift.migrate_branch(ws, emit=said.append)
    assert [r.id for r in _fragment(origin).rows] == ["a"]
    assert git(origin, "rev-parse", "feat/live") == git(ws, "rev-parse", "HEAD")
    assert (marker_at(ws) or {})["placement"] == "quiet"
    assert any("again" in line and "profiles" in line for line in said)
    before = _state(origin, ws)
    with pytest.raises(SettingsError, match="will not choose"):
        drift.migrate_branch(ws)
    assert _state(origin, ws) == before


def test_a_profiles_file_that_only_changed_version_is_no_change(
    tmp_path: Path, proposed: list[str]
) -> None:
    body = "profiles:\n  dev:\n    purpose: old\n    secrets: []\ndefault: dev\n"
    _, ws = _branch(
        tmp_path, {PROFILES: "schema_version: 2\n" + body + "forge:\n  type: github\n"},
        base={PROFILES: "schema_version: 1\n" + body + "forge:\n  type: github\n"},
        config={NEW_PROFILES: _v3(PROFILES_TEXT).replace("old", "theirs")},
    )  # fmt: skip
    drift.migrate_branch(ws)
    assert git(ws, "diff", "--name-only", "origin/main", "HEAD") == ""
    assert proposed == []
