"""`fr epic create|close`, `fr journal add|resolve --scope epic`, closed and delivered under
quiet and stealth (spec 2026-12-09-epics-off-repo R1, R4, R5, R8, R9; plan phase 1, task 4).

Real fixtures: the placement branch is in a LOCAL bare repo; "another host" is a second
clone of it that pushes. git is never mocked.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.cli import app
from fr.epic.model import EpicError
from fr.epic.root import closed_record, parse_closed
from fr.journal.model import JournalEntry, appended_journal_text, parse_journal
from typer.testing import CliRunner

from tests.unit.epic_root_repos import (
    Placed,
    commit_placement,
    fetch_placement,
    placed,
    placement_worktree,
    push_from,
    second_clone,
)
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

KINDS = [paths.QUIET, paths.STEALTH]
EPIC_REL = f"{paths.KIND_DIRS['epic']}/demo.md"
JOURNAL_REL = f"{paths.KIND_DIRS['journal-epics']}/demo.md"
ONE_SUB = """\
---
fr_schema: 1
---
# Demo

## Brief
B.

## Vocabulary
V.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | first | | | The first. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|
{questions}
## Non-goals
None.
"""


def _fr(fixture: Placed, monkeypatch: pytest.MonkeyPatch, *argv: str):
    monkeypatch.chdir(fixture.root)
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root)}
    return CliRunner().invoke(app, list(argv), env=env)


def _changed(fixture: Placed) -> list[str]:
    """The files the placement branch's tip commit changed."""
    return sorted(git(fixture.remote, "show", "--name-only", "--format=", fixture.branch).split())


def _created(fixture: Placed, monkeypatch: pytest.MonkeyPatch) -> None:
    result = _fr(fixture, monkeypatch, "epic", "create", "demo")
    assert result.exit_code == 0, result.output


def _epic_with(fixture: Placed, text: str) -> None:
    epic = paths.epic_write_root(fixture.root) / EPIC_REL
    commit_placement(fixture, {epic: text}, "epic text")


def _sub_spec(fixture: Placed, *, closeout_here: bool, closeout_at_ref: bool) -> Path:
    """A spec naming demo#S1 in feature root `feat__x`, with a merged record; the closing
    record is in the worktree, at the ref (pushed by another host), or neither."""
    froot = paths.space_for(fixture.root).root / paths.FEATURES_DIR / "feat__x"
    spec = froot / paths.KIND_DIRS["spec"] / "2026-01-01-x-design.md"
    record = f"- merged: {'a' * 40}\n" + ("  closeout: true\n" if closeout_here else "")
    commit_placement(
        fixture,
        {spec: "---\nfr_schema: 2\nepic: demo#S1\n---\n# x\n\n## Implementation Plans\n",
         froot / "merged.yaml": record},
    )  # fmt: skip
    if closeout_at_ref:
        tmp = fixture.root.parent
        other = second_clone(fixture, tmp, name="closer")
        rel = f"{fixture.prefix + '/' if fixture.prefix else ''}{paths.FEATURES_DIR}/feat__x"
        target = other / rel / "merged.yaml"
        target.write_text(f"- merged: {'a' * 40}\n  closeout: true\n")
        git(other, "commit", "-qam", "close out")
        git(other, "push", "-q", "origin", f"HEAD:{fixture.branch}")
        fetch_placement(fixture)
    return spec


@pytest.mark.parametrize("kind", KINDS)
def test_create_writes_the_epic_root_in_one_pushed_commit(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    head = git(fixture.root, "rev-parse", "HEAD").strip()
    _created(fixture, monkeypatch)
    assert _changed(fixture) == sorted([fixture.rel(EPIC_REL), fixture.rel(JOURNAL_REL)])
    assert git(fixture.root, "rev-parse", "HEAD").strip() == head
    assert git(fixture.root, "status", "--porcelain").strip() == ""
    assert not [f for f in fixture.files() if f"/{paths.FEATURES_DIR}/" in f"/{f}" and "epics" in f]


@pytest.mark.parametrize("kind", KINDS)
def test_create_refuses_a_slug_another_host_created_or_closed(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    other = second_clone(fixture, tmp_path)
    push_from(other, fixture, {EPIC_REL: "x\n"})
    result = _fr(fixture, monkeypatch, "epic", "create", "demo")
    assert result.exit_code == 2, result.output
    assert "already exists" in result.output
    push_from(other, fixture, {"closed.yaml": "- epic: gone\n  closed: '2026-12-01T00:00:00Z'\n"})
    result = _fr(fixture, monkeypatch, "epic", "create", "gone")
    assert result.exit_code == 2, result.output
    assert "closed" in result.output


@pytest.mark.parametrize("kind", KINDS)
def test_journal_add_and_resolve_land_on_the_placement_branch(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _created(fixture, monkeypatch)
    added = _fr(
        fixture, monkeypatch, "journal", "add", "--scope", "epic", "--slug", "demo",
        "--kind", "finding", "--id", "f1", "--title", "a finding", "--body", "b",
        "--state", "open", "--review-scope", "in",
    )  # fmt: skip
    assert added.exit_code == 0, added.output
    resolved = _fr(
        fixture, monkeypatch, "journal", "resolve", "--scope", "epic", "--slug", "demo",
        "--id", "f1", "--state", "fixed", "--note", "done",
    )  # fmt: skip
    assert resolved.exit_code == 0, resolved.output
    ids = [e.id for e in parse_journal(fixture.show(fixture.rel(JOURNAL_REL)))]
    assert ids[0] == "f1" and len(ids) == 2
    assert _changed(fixture) == [fixture.rel(JOURNAL_REL)]
    assert git(placement_worktree(fixture), "status", "--porcelain").strip() == ""


@pytest.mark.parametrize("kind", KINDS)
def test_journal_add_checks_the_fetched_tip(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another host added `d9` after this worktree last moved: the duplicate-id check reads
    the tip the write builds on, so it refuses and writes nothing."""
    fixture = placed(kind, tmp_path)
    _created(fixture, monkeypatch)
    other = second_clone(fixture, tmp_path)
    git(other, "pull", "-q", "--ff-only", "origin", fixture.branch)
    theirs = other / fixture.rel(JOURNAL_REL)
    entry = JournalEntry(
        kind="discovery", scope="epic", id="d9", created="2026-12-01T00:00:00+00:00",
        title="theirs", body="body",
    )  # fmt: skip
    theirs.write_text(appended_journal_text(theirs.read_text(), "demo", entry))
    git(other, "commit", "-qam", "theirs")
    git(other, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    before = fixture.tip()
    result = _fr(
        fixture, monkeypatch, "journal", "add", "--scope", "epic", "--slug", "demo",
        "--kind", "discovery", "--id", "d9", "--title", "mine", "--body", "b",
    )  # fmt: skip
    assert result.exit_code == 2, result.output
    assert "already exists" in result.output
    assert fixture.tip() == before
    assert git(placement_worktree(fixture), "status", "--porcelain").strip() == ""


@pytest.mark.parametrize("kind", KINDS)
def test_close_appends_a_record_and_moves_nothing(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _created(fixture, monkeypatch)
    _epic_with(fixture, ONE_SUB.format(questions=""))
    _sub_spec(fixture, closeout_here=True, closeout_at_ref=False)
    preview = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline")
    assert preview.exit_code == 0, preview.output
    assert "would record demo closed in epics/closed.yaml" in preview.output
    before = sorted(fixture.files())
    done = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline", "--yes")
    assert done.exit_code == 0, done.output
    assert sorted(fixture.files()) == sorted({*before, fixture.rel("closed.yaml")})
    assert _changed(fixture) == [fixture.rel("closed.yaml")]
    import yaml

    records = yaml.safe_load(fixture.show(fixture.rel("closed.yaml")))
    assert [r["epic"] for r in records] == ["demo"] and records[0]["closed"]
    status = _fr(fixture, monkeypatch, "epic", "status", "demo", "--offline")
    assert status.exit_code == 0 and "closed" in status.output, status.output
    check = _fr(fixture, monkeypatch, "epic", "check", "--offline")
    assert "no live epics" in check.output, check.output
    again = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline", "--yes")
    assert again.exit_code == 2 and "closed" in again.output, again.output
    create = _fr(fixture, monkeypatch, "epic", "create", "demo")
    assert create.exit_code == 2, create.output


@pytest.mark.parametrize("when", ["2026-12-01T10:00:00+00:00", "2026-12-01", "x" * 300])
def test_a_closed_record_is_the_text_it_always_was(when: str) -> None:
    assert closed_record("big-one", when) == f"- epic: big-one\n  closed: '{when}'\n"


@pytest.mark.parametrize(
    ("slug", "when"),
    [("big", "2026-12-01'\n- epic: other\n  closed: 'x"), ("a: b\n- x", "2026"), ("12", "\x1b[2J")],
)
def test_a_closed_record_is_one_record_whatever_it_is_given(slug: str, when: str) -> None:
    assert parse_closed(closed_record(slug, when), "x") == {slug: when}


@pytest.mark.parametrize(
    "text",
    ["- epic: big\n  closed: 2026-13-45\n", "- epic: big\n  closed: [a]\n", "x: " + "[" * 100_000],
)
def test_a_closed_file_that_cannot_be_read_is_refused_by_name(text: str) -> None:
    with pytest.raises(EpicError, match=r"^closed\.yaml") as refused:
        parse_closed(text, "closed.yaml")
    assert len(str(refused.value)) < 1000


@pytest.mark.parametrize("kind", KINDS)
def test_close_refuses_undelivered_open_and_unpushed(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _created(fixture, monkeypatch)
    _epic_with(fixture, ONE_SUB.format(questions="| Q1 | Why? | S1 |\n"))
    _sub_spec(fixture, closeout_here=False, closeout_at_ref=False)
    result = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline", "--yes")
    assert result.exit_code == 2, result.output
    assert "S1" in result.output and "Q1 is open" in result.output
    _epic_with(fixture, ONE_SUB.format(questions=""))
    _sub_spec(fixture, closeout_here=True, closeout_at_ref=False)
    epic = paths.epic_write_root(fixture.root) / EPIC_REL
    epic.write_text(epic.read_text() + "\n")
    before = fixture.tip()
    result = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline", "--yes")
    assert result.exit_code == 2, result.output
    assert "not on the remote" in result.output or "uncommitted" in result.output
    git(placement_worktree(fixture), "commit", "-qam", "local only")
    result = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline")
    assert result.exit_code == 2 and "not on the remote" in result.output, result.output
    assert fixture.tip() == before


@pytest.mark.parametrize("kind", KINDS)
def test_delivered_reads_a_closeout_at_the_ref(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _created(fixture, monkeypatch)
    _epic_with(fixture, ONE_SUB.format(questions=""))
    _sub_spec(fixture, closeout_here=False, closeout_at_ref=True)
    status = _fr(fixture, monkeypatch, "epic", "status", "demo", "--offline")
    assert status.exit_code == 0, status.output
    assert "(closed out)" in status.output
    preview = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline")
    assert preview.exit_code == 0, preview.output


@pytest.mark.parametrize("kind", KINDS)
def test_close_yes_judges_the_tip_not_a_stale_worktree(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another host pushed the sub-feature's spec and its close-out; this host has not
    fetched. The preview and `close --yes` both judge the fetched tip (R3, R8)."""
    fixture = placed(kind, tmp_path)
    _created(fixture, monkeypatch)
    _epic_with(fixture, ONE_SUB.format(questions=""))
    other = second_clone(fixture, tmp_path, name="closer")
    froot = other / fixture.prefix / paths.FEATURES_DIR / "feat__x"
    spec = froot / paths.KIND_DIRS["spec"] / "2026-01-01-x-design.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("---\nfr_schema: 2\nepic: demo#S1\n---\n# x\n\n## Implementation Plans\n")
    (froot / "merged.yaml").write_text(f"- merged: {'a' * 40}\n  closeout: true\n")
    git(other, "add", "-A")
    git(other, "commit", "-qm", "feat/x closed out")
    git(other, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    preview = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline")
    assert preview.exit_code == 0, preview.output
    assert "would record demo closed" in preview.output
    done = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline", "--yes")
    assert done.exit_code == 0, done.output
    assert "epic: demo" in fixture.show(fixture.rel("closed.yaml"))


@pytest.mark.parametrize("kind", KINDS)
def test_an_unparseable_merged_or_closed_file_refuses(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _created(fixture, monkeypatch)
    _epic_with(fixture, ONE_SUB.format(questions=""))
    spec = _sub_spec(fixture, closeout_here=False, closeout_at_ref=False)
    merged = spec.parents[len(Path(paths.KIND_DIRS["spec"]).parts)] / "merged.yaml"
    commit_placement(fixture, {merged: "- [unclosed\n"}, "bad merged")
    status = _fr(fixture, monkeypatch, "epic", "status", "demo", "--offline")
    assert status.exit_code == 2 and "merged.yaml" in status.output, status.output
    commit_placement(fixture, {merged: f"- merged: {'a' * 40}\n"}, "good merged")
    closed = paths.epic_write_root(fixture.root) / "closed.yaml"
    commit_placement(fixture, {closed: "epic: [not a list\n"}, "bad closed")
    for argv in (("epic", "status", "demo", "--offline"), ("epic", "check", "--offline"),
                 ("epic", "create", "other"), ("epic", "close", "demo", "--offline")):  # fmt: skip
        result = _fr(fixture, monkeypatch, *argv)
        assert result.exit_code == 2 and "closed.yaml" in result.output, (argv, result.output)


@pytest.mark.parametrize("kind", KINDS)
def test_resolve_discharges_an_owed_entry_only_the_tip_holds(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r1: another host added owed entry `o1` after this worktree last moved. The
    resolve reads the tip it lands on, so it discharges `o1` (an owed entry is refused unless
    discharged) and prints the record id the tip gives it."""
    fixture = placed(kind, tmp_path)
    _created(fixture, monkeypatch)
    other = second_clone(fixture, tmp_path)
    git(other, "pull", "-q", "--ff-only", "origin", fixture.branch)
    theirs = other / fixture.rel(JOURNAL_REL)
    entry = JournalEntry(
        kind="owed", scope="epic", id="o1", created="2026-12-01T00:00:00+00:00",
        title="theirs", body="body",
    )  # fmt: skip
    theirs.write_text(appended_journal_text(theirs.read_text(), "demo", entry))
    git(other, "commit", "-qam", "theirs")
    git(other, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    result = _fr(
        fixture, monkeypatch, "journal", "resolve", "--scope", "epic", "--slug", "demo",
        "--id", "o1", "--state", "fixed", "--note", "done",
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    assert "o1 → fixed (record o1-" in result.output
    ids = [e.id for e in parse_journal(fixture.show(fixture.rel(JOURNAL_REL)))]
    assert ids[0] == "o1" and len(ids) == 2


def _race_on_first_push(
    monkeypatch: pytest.MonkeyPatch, fixture: Placed, tmp_path: Path, files: dict[str, str]
) -> None:
    """Another host pushes *files* while this command's first attempt is between its build
    and its push: the real push is then refused by the moved remote, and the retry builds
    on the new tip. git is real; only the moment of the other push is chosen."""
    import fr.epic.root as root

    real = root._push
    other = second_clone(fixture, tmp_path, name="racer")
    calls: list[int] = []

    def racing(h, head, base):  # type: ignore[no-untyped-def]
        if not calls:
            push_from(other, fixture, files, "theirs, mid-attempt")
        calls.append(1)
        return real(h, head, base)

    monkeypatch.setattr(root, "_push", racing)


@pytest.mark.parametrize("kind", KINDS)
def test_create_rechecks_the_slug_when_another_host_creates_it_mid_attempt(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review l-tests-r1: the retry rebuilds on the new tip and re-runs the slug check, so
    the other host's epic is neither overwritten nor duplicated."""
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    _race_on_first_push(monkeypatch, fixture, tmp_path, {EPIC_REL: "theirs\n"})
    before = None
    result = _fr(fixture, monkeypatch, "epic", "create", "demo")
    assert result.exit_code == 2, result.output
    assert "already exists" in result.output
    assert fixture.show(fixture.rel(EPIC_REL)) == "theirs\n"
    before = fixture.tip()
    assert git(fixture.remote, "log", "-1", "--format=%s", fixture.branch).strip() == (
        "theirs, mid-attempt"
    ), before
    assert git(placement_worktree(fixture), "status", "--porcelain").strip() == ""


@pytest.mark.parametrize("kind", KINDS)
def test_close_rechecks_when_another_host_closes_it_mid_attempt(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review l-tests-r1: another host closes demo during this close's first attempt; the
    retry re-runs the checks on the new tip and refuses, so `closed.yaml` holds one record."""
    import yaml

    fixture = placed(kind, tmp_path)
    _created(fixture, monkeypatch)
    _epic_with(fixture, ONE_SUB.format(questions=""))
    _sub_spec(fixture, closeout_here=True, closeout_at_ref=False)
    record = "- epic: demo\n  closed: '2026-12-01T00:00:00+00:00'\n"
    _race_on_first_push(monkeypatch, fixture, tmp_path, {"closed.yaml": record})
    done = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline", "--yes")
    assert done.exit_code == 2, done.output
    assert "closed" in done.output
    records = yaml.safe_load(fixture.show(fixture.rel("closed.yaml")))
    assert [r["epic"] for r in records] == ["demo"]
    assert git(placement_worktree(fixture), "status", "--porcelain").strip() == ""
