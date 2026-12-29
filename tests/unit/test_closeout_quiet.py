"""Close-out under quiet and stealth is one write to the placement branch (spec
2026-12-03-metadata-off-product-branch R8-R12; plan 2026-12-07-readers-and-closeout
phase 5).

`fr.closeout.close_out` checks the Test Plan outcomes, files the run's out-of-scope
findings as issues, appends the `merged.yaml` record and pushes `fr` once: no branch and
no pull request on the product remote. A second call changes nothing and says "already
closed out"; a step with no outcome holds it, loudly. Every repo is a local sandbox with a
bare origin; the forge is a fake that records every call.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import clear_fold_cache
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from fr.journal.model import (
    JournalEntry,
    append_journal_entry,
    parse_journal,
    resolution_entry,
)
from fr.placement.merged import MergedPr, append_record, proof, recorded_heads
from typer.testing import CliRunner

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_stealthy as stealthy
from tests.unit.placement_product import _home
from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo
from tests.unit.test_placement_quiet import push_quiet_switch

__all__ = ["_home", "stealthy"]

QUIET_FILING = "schema: 1\nplacement: quiet\n"
"""A quiet switch that leaves the forge's issues and labels on, so findings are filed."""


@pytest.fixture
def quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CleanProduct:
    from fr.artifacts.paths import space_for

    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET_FILING)
    git(repo, "checkout", "-q", "-b", "feat/view")
    monkeypatch.chdir(repo)
    space = space_for(repo)
    assert space.placement == "quiet"
    return CleanProduct(repo, space)


REPO = "derio-net/widgets"
ME = "fr-bot"
CREATED = "2026-12-01T10:00:00+00:00"


A = feature_id_of("a")
A_ROOT = feature_path("a")


@dataclass(frozen=True)
class Side:
    """Where the spec side of a feature is below *root*, under `repo` or outside it."""

    root: Path
    name: str
    repo: bool = False

    @property
    def id(self) -> str:
        return feature_id_of(self.name)

    def _at(self, kind: str, there: str) -> Path:
        if not self.repo:
            return self.root / there
        return self.root / KIND_DIRS[kind] / f"{self.id}{Path(there).suffix}"

    @property
    def spec(self) -> Path:
        return self._at("spec", "spec.md")

    @property
    def journal(self) -> Path:
        return self._at("journal-specs", "spec-journal.md")

    @property
    def run(self) -> Path:
        return self._at("run", f"runs/{self.name}/run.yaml")


def _journal(froot: Path) -> Path:
    return froot / "spec-journal.md"


def _after(froot: Path) -> Path:
    """The part of the spec's journal that is recorded after the merge."""
    return froot / "after-merge" / "spec-journal.md"


def _merged(froot: Path) -> Path:
    return froot / "after-merge" / "merged.yaml"


def _spec_text(*, nothing_step: bool = False) -> str:
    second = "Nothing to walk: the change is internal." if nothing_step else "Read the log."
    return (
        "# A\n\n## Requirements\n\n| ID | Requirement |\n|---|---|\n| R1 | It spins. |\n\n"
        f"## Test Plan\n\n1. Run the widget and see it spin.\n2. {second}\n\n"
        "## Implementation Plans\n"
    )


class FakeGh:
    """The four issue calls `archive_followups.file_open_ends` makes, recorded."""

    def __init__(self) -> None:
        self.issues: list[dict[str, Any]] = []
        self.calls: list[tuple[str, Any]] = []

    def list_issues(self, repo: str, state: str, limit: int, fields: str = "") -> list[dict]:
        self.calls.append(("list_issues", repo))
        return [dict(i) for i in self.issues]

    def viewer_login(self) -> str:
        return ME

    def ensure_labels(self, repo: str, labels: list[str]) -> None:
        self.calls.append(("ensure_labels", (repo, tuple(labels))))

    def create_issue(self, repo: str, *, title: str, body: str, labels: Any = ()) -> str:
        url = f"https://example.com/{repo}/issues/{len(self.issues) + 1}"
        self.calls.append(("create_issue", (repo, title, body, tuple(sorted(labels)))))
        self.issues.append({"number": len(self.issues) + 1, "url": url, "body": body,
                            "author": {"login": ME}})  # fmt: skip
        return url

    def writes(self) -> list[tuple[str, Any]]:
        return [c for c in self.calls if c[0] in ("create_issue", "ensure_labels")]


class FakeForge:
    """The close-out's forge port: merged PRs (none: every merge here is a git merge) and
    the issue client."""

    def __init__(self) -> None:
        self.repo = REPO
        self.gh = FakeGh()

    def merged_prs(self, branch: str) -> list[MergedPr]:
        return []

    def issues(self) -> FakeGh:
        return self.gh


def _entry(eid: str, title: str, body: str = "x", kind: str = "discovery") -> JournalEntry:
    return JournalEntry(
        kind=kind,  # type: ignore[arg-type]
        scope="spec",
        id=eid,
        created=CREATED,
        title=title,
        body=body,
        state="open" if kind == "finding" else None,
    )


def write_spec_side(froot: Path, name: str, *, outcomes: tuple[int, ...], finding: bool,
                    nothing_step: bool = False, repo: bool = False) -> None:  # fmt: skip
    """The spec, its journal (outcomes, one out-of-scope finding) and the run cursor of
    feature *name* below *froot*, its directory or (*repo*) a checkout."""
    side = Side(froot, name, repo)
    for path in (side.spec, side.journal, side.run):
        path.parent.mkdir(parents=True, exist_ok=True)
    side.spec.write_text(_spec_text(nothing_step=nothing_step))
    append_journal_entry(side.journal, side.id, _entry("seed", "seed"))
    for n in outcomes:
        append_journal_entry(
            side.journal,
            side.id,
            _entry(
                f"test-plan-step-{n}",
                f"Test Plan step {n}: ran",
                f"Step: s\n\nEvidence: it ran {n}",
            ),  # fmt: skip
        )
    if finding:
        found = _entry("f1", "the widget log is noisy", "The log repeats itself.", "finding")
        append_journal_entry(side.journal, side.id, found)
        moved = resolution_entry(
            target=found, scope="spec", taken={"seed", "f1"}, created=CREATED,
            state="out-of-scope", body="true, but not this change's",
        )  # fmt: skip
        append_journal_entry(side.journal, side.id, moved)
    emitted = side.spec.relative_to(froot).as_posix()
    side.run.write_text(
        f"run: {side.id}\nworkflow: fr-goal@1\nbranch: feat/{name}\n"
        "started: '2026-12-01T09:00:00Z'\ncursor: deliver\nsteps:\n  brainstorm:\n"
        f"    state: done\n    emitted: {{spec: {emitted}}}\n"
        "  deliver: {state: done}\n"
    )


def merged(product: CleanProduct, name: str = "a", *, outcomes: tuple[int, ...] = (1, 2),
           finding: bool = True, merge: bool = True) -> Path:  # fmt: skip
    """Feature *name*: claimed, its spec side committed and pushed on the placement
    branch, and (with *merge*) merged into main."""
    product.feature(name)
    froot = product.feature_root(name)
    write_spec_side(froot, name, outcomes=outcomes, finding=finding)
    product.fr_commit(name, f"chore(fr): seed {name}")
    if merge:
        product.merge(name)
    git(product.root, "fetch", "-q", "origin")
    return froot


def _remote_refs(product: CleanProduct) -> list[str]:
    origin = Path(git(product.ops, "remote", "get-url", "origin").strip())
    return git(origin, "for-each-ref", "--format=%(refname)").split()


def _origin_fr(product: CleanProduct) -> str:
    origin = Path(git(product.ops, "remote", "get-url", "origin").strip())
    return git(origin, "rev-parse", "fr").strip()


@pytest.fixture
def pushes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every quiet push of `fr` a close-out makes (`atomic_push`), by branch."""
    import fr.git_policy.push as push

    seen: list[str] = []
    real = push.atomic_push

    def counting(root, fr_root, remote, branch, **kw):  # type: ignore[no-untyped-def]
        seen.append(branch)
        return real(root, fr_root, remote, branch, **kw)

    monkeypatch.setattr(push, "atomic_push", counting)
    return seen


def _cli(root: Path, *argv: str):  # type: ignore[no-untyped-def]
    clear_fold_cache()
    return CliRunner().invoke(
        app, ["closeout", *argv], env={**os.environ, "FR_REPO_ROOT": str(root)}
    )


# --- task 1: one write, and a second call changes nothing (R8) ----------------------


def test_a_close_out_is_one_push_of_fr_and_no_branch_on_the_product(
    quiet: CleanProduct, pushes: list[str]
) -> None:
    from fr.closeout import close_out

    froot = merged(quiet)
    journal = _journal(froot)
    before_outcomes = journal.read_text().count("test-plan-step-")
    fr_before = _origin_fr(quiet)
    forge = FakeForge()

    out = close_out(quiet.root, feature=A, forge=forge)

    assert out.state == "closed", out
    assert out.notices == (), out
    # (a) nothing new for the steps already recorded
    assert journal.read_text().count("test-plan-step-") == before_outcomes
    # (b) the out-of-scope finding is filed through the forge port, and deferred to it
    (created,) = [c for c in forge.gh.calls if c[0] == "create_issue"]
    assert created[1][1] == "the widget log is noisy"
    assert f"<!-- fr:journal spec/{A}/f1 -->" in created[1][2]
    assert [u for _, u in out.filed] == [f"https://example.com/{REPO}/issues/1"]
    entries = parse_journal(_after(froot).read_text())
    assert any(e.tracked_by == out.filed[0][1] for e in entries)
    # (c) the merged record, as `fr archive --branch` appends it
    sha = git(quiet.root, "rev-parse", "origin/main").strip()
    assert yaml.safe_load(_merged(froot).read_text())[0]["merged"] == sha
    # (d) one push of fr, one commit, nothing on the product remote
    assert pushes == ["fr"]
    fr_after = _origin_fr(quiet)
    assert git(quiet.space.root, "rev-list", "--count", f"{fr_before}..{fr_after}").strip() == "1"
    refs = _remote_refs(quiet)
    assert not [r for r in refs if "chore/archive-" in r or "chore/closeout-" in r], refs
    assert git(quiet.space.root, "status", "--porcelain").strip() == ""


def test_a_second_close_out_changes_nothing_and_says_so(
    quiet: CleanProduct, pushes: list[str]
) -> None:
    from fr.closeout import close_out

    merged(quiet)
    forge = FakeForge()
    assert close_out(quiet.root, feature=A, forge=forge).state == "closed"
    head = git(quiet.space.root, "rev-parse", "HEAD")
    writes = len(forge.gh.writes())
    pushes.clear()

    again = close_out(quiet.root, feature=A, forge=forge)

    assert again.state == "already"
    assert git(quiet.space.root, "rev-parse", "HEAD") == head
    assert pushes == []
    assert len(forge.gh.writes()) == writes
    result = _cli(quiet.root, "feature", "--feature", A)
    assert result.exit_code == 0, result.output
    assert "already closed out" in result.output
    assert git(quiet.space.root, "rev-parse", "HEAD") == head


def _spec_side(product: CleanProduct) -> Path:
    froot = product.feature_root("a")
    write_spec_side(froot, "a", outcomes=(1, 2), finding=False)
    product.fr_commit("a", "chore(fr): seed a")
    return froot


def _closed_twice(product: CleanProduct, froot: Path) -> list[dict[str, Any]]:
    """The merge records one `fr closeout feature` leaves; a second one changes nothing."""
    git(product.root, "fetch", "-q", "origin")
    for said in ("closed out", "already closed out"):
        result = _cli(product.root, "feature", "--feature", A)
        assert result.exit_code == 0 and said in result.output, result.output
        if said == "closed out":
            left = _merged(froot).read_bytes()
    assert _merged(froot).read_bytes() == left
    return yaml.safe_load(left)


def test_a_close_out_records_the_head_that_landed(quiet: CleanProduct) -> None:
    *_, third = quiet.three_heads("a")
    froot = _spec_side(quiet)
    sha = quiet.merge("a")
    assert _closed_twice(quiet, froot) == [
        {"merged": sha, "head": third, "landed": True, "closeout": True}
    ]


def test_a_close_out_that_cannot_tell_the_landed_head_lists_evidence(
    quiet: CleanProduct,
) -> None:
    """A fast-forward proves no head. What a branch used again points at now is no evidence of
    this feature's merge: a later pull request's gate would be filed under it."""
    heads = quiet.three_heads("a")
    froot = _spec_side(quiet)
    quiet.merge("a", ff=True)
    git(quiet.root, "branch", "-q", "-D", "feat/a")
    git(quiet.root, "checkout", "-q", "-b", "feat/a", "main")
    git(quiet.root, "commit", "-q", "--allow-empty", "-m", "another feature")
    again = git(quiet.root, "rev-parse", "HEAD").strip()
    git(quiet.root, "push", "-q", "origin", "feat/a")
    git(quiet.root, "checkout", "-q", quiet.home)
    quiet.merge("a")
    record = _closed_twice(quiet, froot)[0]
    assert "head" not in record and "landed" not in record
    assert set(record["evidence"]) == set(heads) and again not in record["evidence"]


def test_a_close_out_of_a_feature_with_no_recorded_head_lists_its_live_one(
    quiet: CleanProduct,
) -> None:
    quiet.feature("a", push=False)
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    froot = _spec_side(quiet)
    quiet.merge("a", ff=True)
    record = _closed_twice(quiet, froot)[0]
    assert "head" not in record and record["evidence"] == [head]


@pytest.mark.parametrize("ff", [False, True], ids=["true merge", "fast-forward"])
def test_a_close_out_lists_only_the_heads_of_the_merge_it_records(
    quiet: CleanProduct, ff: bool
) -> None:
    """The feature had no head recorded before its merge, `fr archive` recorded its live one
    since, and the branch was used again and merged: that later tip shows another merge."""
    from fr.placement.ledger import FeatureUntold, feature_of_pr

    quiet.feature("a", push=False)
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    froot = _spec_side(quiet)
    quiet.merge("a", ff=ff)
    merged = quiet.view().get(A)
    assert merged is not None
    append_record(froot, merged.sha, **proof(merged))  # what `fr archive --branch` records
    quiet.record("a", head)
    assert head in recorded_heads(froot)
    git(quiet.root, "branch", "-q", "-D", "feat/a")
    git(quiet.root, "checkout", "-q", "-b", "feat/a", "main")
    git(quiet.root, "commit", "-q", "--allow-empty", "-m", "another feature")
    later = git(quiet.root, "rev-parse", "HEAD").strip()
    git(quiet.root, "push", "-q", "origin", "+feat/a")
    git(quiet.root, "checkout", "-q", quiet.home)
    merge = quiet.merge("a")

    records = [r for r in _closed_twice(quiet, froot) if "merged" in r]

    assert [r["evidence"] for r in records] == [[head], [head]]
    if ff:  # its head is its merge, which has never named a pull request
        return
    with pytest.raises(FeatureUntold):
        feature_of_pr(quiet.layout(), 99, "feat/a", (merge, later))


def test_a_feature_closed_out_by_an_older_record_stays_closed(quiet: CleanProduct) -> None:
    _, second, _ = quiet.three_heads("a")
    froot = _spec_side(quiet)
    sha = quiet.merge("a")
    old = f"- merged: {sha}\n  head: {second}\n  closeout: true\n"
    _merged(froot).parent.mkdir(parents=True, exist_ok=True)
    _merged(froot).write_text(old)
    quiet.fr_commit("a", "chore(fr): close out feat/a")
    git(quiet.root, "fetch", "-q", "origin")
    result = _cli(quiet.root, "feature", "--feature", A)
    assert result.exit_code == 0 and "already closed out" in result.output, result.output
    assert _merged(froot).read_text() == old


def test_the_feature_may_be_named_by_its_branch(quiet: CleanProduct) -> None:
    from fr.closeout import close_out

    merged(quiet, finding=False)
    assert close_out(quiet.root, feature="feat/a", forge=FakeForge()).state == "closed"


def test_an_unmerged_feature_is_refused_and_nothing_is_written(quiet: CleanProduct) -> None:
    from fr.closeout import CloseOutRefused, close_out

    froot = merged(quiet, merge=False)
    head = git(quiet.space.root, "rev-parse", "HEAD")
    forge = FakeForge()
    with pytest.raises(CloseOutRefused, match="not merged"):
        close_out(quiet.root, feature=A, forge=forge)
    assert not _merged(froot).exists()
    assert git(quiet.space.root, "rev-parse", "HEAD") == head
    assert forge.gh.calls == []


@pytest.mark.parametrize("bad", ["../x", "feat__a/../../b", ".git", "", ".."])
def test_a_feature_id_that_is_not_one_path_segment_is_refused(
    quiet: CleanProduct, bad: str
) -> None:
    from fr.closeout import CloseOutRefused, close_out

    merged(quiet, finding=False)
    with pytest.raises(CloseOutRefused):
        close_out(quiet.root, feature=bad, forge=FakeForge())


def test_the_repo_placement_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.closeout import CloseOutRefused, close_out

    from tests.unit.settings_repo import make_repo

    repo = make_repo(tmp_path)
    monkeypatch.chdir(repo)
    with pytest.raises(CloseOutRefused, match="repo"):
        close_out(repo, feature=A, forge=FakeForge())


# --- task 2: a held close-out is loud (R9) -------------------------------------------


def test_a_step_with_no_outcome_holds_the_close_out(quiet: CleanProduct, pushes: list[str]) -> None:
    from fr.closeout import close_out

    froot = merged(quiet, outcomes=(1,))
    head = git(quiet.space.root, "rev-parse", "HEAD")
    forge = FakeForge()

    out = close_out(quiet.root, feature=A, forge=forge)

    assert out.state == "held"
    (hold,) = out.holds
    assert "step 2" in hold.reason and "Read the log." in hold.reason
    assert any(c.startswith(f"fr closeout outcome --run {A} --step 2 ") for c in hold.commands)
    assert not _merged(froot).exists()
    assert git(quiet.space.root, "rev-parse", "HEAD") == head
    assert pushes == [] and forge.gh.calls == []


def test_the_verb_exits_non_zero_with_each_reason_when_held(quiet: CleanProduct) -> None:
    froot = merged(quiet, outcomes=())

    result = _cli(quiet.root, "feature", "--feature", A)

    assert result.exit_code == 1, result.output
    flat = " ".join(result.output.split())
    assert "step 1" in flat and "step 2" in flat
    assert f"fr closeout outcome --run {A} --step 1 --ran" in flat
    assert "closed out" not in flat
    assert not _merged(froot).exists()


def test_an_unreadable_journal_holds_rather_than_reading_no_outcomes(quiet: CleanProduct) -> None:
    from fr.closeout import close_out

    quiet.feature("a")
    froot = quiet.feature_root("a")
    write_spec_side(froot, "a", outcomes=(1, 2), finding=False)
    journal = _journal(froot)
    journal.write_text(
        journal.read_text()
        + f"\n<!-- fr:journal kind=bogus scope=spec id=x created={CREATED} -->\n### x · bogus · t\n"
    )
    quiet.fr_commit("a", "chore(fr): seed a")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "held"
    assert not _merged(froot).exists()


def test_a_finding_the_forge_cannot_file_holds_the_close_out(quiet: CleanProduct) -> None:
    from fr.closeout import close_out

    froot = merged(quiet)
    forge = FakeForge()

    def refuse(*a: Any, **k: Any) -> str:
        raise RuntimeError("HTTP 502")

    forge.gh.create_issue = refuse  # type: ignore[method-assign]

    out = close_out(quiet.root, feature=A, forge=forge)

    assert out.state == "held"
    assert any("HTTP 502" in h.reason for h in out.holds)
    assert not _merged(froot).exists()


def test_findings_with_no_forge_hold_the_close_out(quiet: CleanProduct) -> None:
    from fr.closeout import close_out

    froot = merged(quiet)
    out = close_out(quiet.root, feature=A, forge=None)
    assert out.state == "held"
    assert any("forge" in h.reason for h in out.holds)
    assert not _merged(froot).exists()


# --- task 3: findings are filed, and no close-out writes another feature (R11, R12) --


def _repo_filing(tmp_path: Path, *, issues: str = "on", name: str = "a") -> list[tuple[str, Any]]:
    """The forge calls the `repo` close-out makes for the same journal text, under
    `forge.issues: <issues>`: the qids the close-out brief names (`archive_issue_args`),
    gated, selected and filed by `fr archive --issues`'s own code (`_open_ends_step`)."""
    from fr import archive_followups as af
    from fr.archive import _read_any_version
    from fr.run.closeout import archive_issue_args
    from fr.settings import ForgeQuietError, require_forge

    from tests.unit.settings_repo import land_on_main

    plain = tmp_path / "plain"
    plain.mkdir()
    repo = make_repo(plain)
    land_on_main(repo, f"schema: 1\nforge:\n  issues: {issues}\n")
    write_spec_side(repo, name, outcomes=(1, 2), finding=True, repo=True)
    state = _read_any_version(Side(repo, name, repo=True).run.read_text())
    assert state is not None
    gh = FakeGh()
    try:
        require_forge(repo, "issues", "labels")
    except ForgeQuietError:
        assert archive_issue_args(repo, state) == ["--no-issues"]
        return gh.writes()
    args = archive_issue_args(repo, state)
    assert args[0] == "--issues", args
    listed = af.open_ends(repo, [("spec", feature_id_of(name))])
    chosen, refused = af.select(listed, args[1], repo)
    assert not refused
    af.file_open_ends(repo, chosen, gh, REPO)  # type: ignore[arg-type]
    return gh.writes()


def test_quiet_files_findings_exactly_as_the_repo_close_out_files_them(
    quiet: CleanProduct, tmp_path: Path
) -> None:
    from fr.closeout import close_out

    froot = merged(quiet)
    forge = FakeForge()

    out = close_out(quiet.root, feature=A, forge=forge)

    assert out.state == "closed", out
    expected = _repo_filing(tmp_path)
    assert [c[0] for c in expected] == ["ensure_labels", "create_issue"]
    under_repo = str(expected)
    for kind, there in (("journal-specs", "spec-journal.md"), ("spec", "spec.md")):
        under_repo = under_repo.replace(f"{KIND_DIRS[kind]}/{A}.md", f"{A_ROOT}/{there}")
    assert str(forge.gh.writes()) == under_repo
    assert [q for q, _ in out.filed] == [f"spec/{A}/f1"]
    assert _merged(froot).is_file()


def test_stealth_files_findings_as_the_repo_close_out_does_with_issues_off(
    stealthy: CleanProduct, tmp_path: Path
) -> None:
    """Stealth sets `forge.issues: off` itself (nothing of fr reaches the target, R24), and
    the `repo` close-out under that setting files nothing and leaves the findings in the
    journal: so does the stealth close-out, and it says so (decision p5-stealth-issues)."""
    from fr.closeout import close_out

    froot = merged(stealthy)
    forge = FakeForge()

    out = close_out(stealthy.root, feature=A, forge=forge)

    assert out.state == "closed", out
    assert forge.gh.writes() == _repo_filing(tmp_path, issues="off") == []
    assert out.filed == ()
    assert any("stay in the journal" in n and "forge.issues" in n for n in out.notices)
    assert _merged(froot).is_file()


def _usage_text(run: str) -> str:
    from fr.usage.file import Capture, SessionEntry, UsageFile, dump_usage

    cap = Capture(
        host="h-0a1b2c3d", harness="claude-code", mode="host-worktree",
        captured_at="2026-12-01T14:00:00+00:00", at=["resolve:deliver"],
        sessions=[SessionEntry(session="s1", role="main", steps={})],
    )  # fmt: skip
    return dump_usage(UsageFile(schema_version=2, run=run, captures=[cap]))


@pytest.fixture
def repriced(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every usage file is worth reading and comes back repriced (a new `captured_at`):
    the runs it was asked for are recorded."""
    import fr.usage.backfill as backfill

    asked: list[str] = []

    def fresh(usage, raw, env):  # type: ignore[no-untyped-def]
        asked.append(usage.run)
        caps = tuple(
            c.model_copy(update={"captured_at": "2026-12-08T00:00:00+00:00"})
            for c in usage.captures
        )
        return usage.model_copy(update={"captures": caps})

    monkeypatch.setattr(backfill, "_worth_reading", lambda *a, **k: True)
    monkeypatch.setattr(backfill, "refreshed_file", fresh)
    return asked


def _tree_bytes(product: CleanProduct, rel_dirs: tuple[str, ...]) -> dict[str, bytes]:
    """Every file below *rel_dirs* of the placement worktree, and every blob there on the
    pushed ref, by path."""
    out: dict[str, bytes] = {}
    for rel in rel_dirs:
        top = product.space.root / rel
        for p in sorted(top.rglob("*")) if top.is_dir() else ():
            if p.is_file():
                out[f"wt:{p.relative_to(product.space.root)}"] = p.read_bytes()
    listed = git(product.wt, "ls-tree", "-r", "origin/" + product.fr_push[1])
    prefix = product.space.root.relative_to(product.wt).as_posix()
    for line in listed.splitlines():
        path = line.split("\t", 1)[1]
        rel = path.removeprefix(f"{prefix}/") if prefix != "." else path
        if any(rel.startswith(f"{d}/") for d in rel_dirs):
            out[f"ref:{rel}"] = line.split()[2].encode()
    return out


def test_closing_out_a_leaves_every_file_of_b_byte_identical(
    quiet: CleanProduct, repriced: list[str]
) -> None:
    from fr.closeout import close_out

    froot_a = quiet.feature_root("a")
    quiet.feature("a")
    write_spec_side(froot_a, "a", outcomes=(1, 2), finding=True)
    (froot_a / "runs/a/usage.yaml").write_text(_usage_text(feature_id_of("a")))
    quiet.fr_commit("a", "chore(fr): seed a")
    froot_b = merged(quiet, "b")
    (froot_b / "runs/b/usage.yaml").write_text(_usage_text(feature_id_of("b")))
    (froot_b / "after-merge").mkdir()
    (froot_b / "after-merge/gate-passes.yaml").write_text("[]\n")
    git(quiet.wt, "add", "-A", "--", "features")
    git(quiet.wt, "commit", "-qm", "chore(fr): b's usage and gate passes")
    git(quiet.wt, "push", "-q", "origin", "HEAD:fr")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")
    b_dirs = (feature_path("b"),)
    before = _tree_bytes(quiet, b_dirs)
    usage_a = (froot_a / "runs/a/usage.yaml").read_text()

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "closed", out
    assert repriced == [A]  # a's run is repriced, b's is never read
    assert (froot_a / "runs/a/usage.yaml").read_text() == usage_a  # frozen with its feature
    assert (froot_a / "after-merge/usage/a.yaml").read_text() != usage_a
    changed = git(quiet.space.root, "show", "--name-only", "--format=", "HEAD").split()
    assert changed and all(c.startswith(f"{A_ROOT}/") for c in changed), changed
    assert f"{A_ROOT}/after-merge/usage/a.yaml" in changed
    assert _tree_bytes(quiet, b_dirs) == before


def test_repricing_from_bs_workspace_writes_below_a_only(
    quiet: CleanProduct, repriced: list[str]
) -> None:
    from fr.usage.backfill import refresh_archived

    froot_a = quiet.feature_root("a")
    quiet.feature("a")
    write_spec_side(froot_a, "a", outcomes=(1, 2), finding=False)
    (froot_a / "runs/a/usage.yaml").write_text(_usage_text(feature_id_of("a")))
    quiet.fr_commit("a", "chore(fr): seed a")
    quiet.merge("a")
    merged(quiet, "b", finding=False, merge=False)
    git(quiet.root, "checkout", "-q", "feat/b")  # b's workspace
    b_dirs = (feature_path("b"),)
    before = _tree_bytes(quiet, b_dirs)

    report = refresh_archived(quiet.root, os.environ)

    assert [p.resolve() for p in report.refreshed] == [
        (froot_a / "after-merge/usage/a.yaml").resolve()
    ]
    assert _tree_bytes(quiet, b_dirs) == before


def test_a_record_committed_but_not_pushed_is_pushed_by_the_next_call(
    quiet: CleanProduct, pushes: list[str]
) -> None:
    """An earlier close-out whose push was refused (a crash between its commit and its
    push) left its commit on local `fr`: the next call pushes it and writes nothing new."""
    from fr.closeout import close_out

    merged(quiet, finding=False)
    assert git(quiet.root, "rev-parse", "origin/fr") == git(quiet.space.root, "rev-parse", "HEAD")
    from fr.placement.merged import append_record

    sha = git(quiet.root, "rev-parse", "origin/main").strip()
    append_record(
        quiet.feature_root("a"), sha, head=git(quiet.root, "rev-parse", "feat/a").strip(),
        closeout=True,
    )  # fmt: skip
    git(quiet.space.root, "add", "-A", "--", A_ROOT)
    git(quiet.space.root, "commit", "-qm", "chore(fr): close out feat/a")
    head = git(quiet.space.root, "rev-parse", "HEAD").strip()
    # fr made that commit (the close-out's own, before its push failed): it records the sha,
    # which is what lets a later push publish it (gh#2057)
    from fr.git_policy.vouch import made

    made(quiet.space.root, head)

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "already"
    assert pushes == ["fr"]
    assert _origin_fr(quiet) == head


# --- review of phase 5 ----------------------------------------------------------------


def _archive(root: Path, *argv: str):  # type: ignore[no-untyped-def]
    clear_fold_cache()
    return CliRunner().invoke(app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(root)})


def test_a_merged_record_fr_archive_wrote_does_not_close_the_feature_out(
    quiet: CleanProduct,
) -> None:
    """p5-r1: `fr archive --branch` appends a `merged:` record with no outcome check and
    files nothing. Only a record the close-out itself wrote answers `already`, so the
    close-out still holds on the step with no outcome, and then files the finding."""
    from fr.closeout import close_out

    froot = merged(quiet, outcomes=(1,))
    done = _archive(quiet.root, "archive", "--branch", "feat/a")
    assert done.exit_code == 0, done.output
    git(quiet.root, "fetch", "-q", "origin")
    assert _merged(froot).is_file()
    forge = FakeForge()

    held = close_out(quiet.root, feature=A, forge=forge)

    assert held.state == "held", held
    assert any("step 2" in h.reason for h in held.holds)
    assert forge.gh.calls == []

    journal = _journal(froot)
    append_journal_entry(journal, A, _entry("test-plan-step-2", "Test Plan step 2: ran"))
    git(quiet.space.root, "add", "-A", "--", A_ROOT)
    git(quiet.space.root, "commit", "-qm", "chore(fr): step 2 ran")
    git(quiet.space.root, "push", "-q", "origin", "HEAD:fr")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature=A, forge=forge)

    assert out.state == "closed", out
    assert [q for q, _ in out.filed] == [f"spec/{A}/f1"]
    records = yaml.safe_load(_merged(froot).read_text())
    assert [r.get("closeout") for r in records] == [None, True]
    assert close_out(quiet.root, feature=A, forge=forge).state == "already"


def test_two_close_outs_that_both_pass_the_first_check_file_and_record_once(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p5-r3: a second close-out that started before the first one landed (its early read
    found no record) asks again under the placement's lock: `already`, no second issue,
    no second record."""
    import fr.closeout as closeout

    froot = merged(quiet)
    monkeypatch.setattr(closeout, "_closed_already", lambda *a, **k: (None, False, False))
    forge = FakeForge()

    first = closeout.close_out(quiet.root, feature=A, forge=forge)
    second = closeout.close_out(quiet.root, feature=A, forge=forge)

    assert first.state == "closed", first
    assert second.state == "already", second
    assert [c[0] for c in forge.gh.calls].count("create_issue") == 1
    assert len(yaml.safe_load(_merged(froot).read_text())) == 1
    assert sum(1 for e in parse_journal(_after(froot).read_text()) if e.tracked_by) == 1


def test_a_refused_push_after_filing_names_the_issues_it_filed(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p5-r4: the issues are on the forge although nothing landed on the placement branch;
    the verb says which, and never "nothing written"."""
    import fr.closeout as closeout
    import fr.git_policy.push as push

    froot = merged(quiet)
    forge = FakeForge()
    monkeypatch.setattr(closeout, "close_out_forge", lambda root: (forge, ""))

    def refused(*a: Any, **k: Any) -> list[str]:
        raise push.PushRefusedError("the remote said no")

    monkeypatch.setattr(push, "_atomic_push", refused)

    result = _cli(quiet.root, "feature", "--feature", A)

    assert result.exit_code == 2, result.output
    flat = " ".join(result.output.split())
    assert f"filed: spec/{A}/f1 -> https://example.com/{REPO}/issues/1" in flat
    assert "nothing recorded on the placement branch" in flat
    assert "nothing written" not in flat
    assert not _merged(froot).exists()


def test_a_filing_hold_names_the_issues_already_filed(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p5-r4: with two findings, the first filed and the second refused, the held verb
    lists the filed one and says nothing was recorded on the placement branch."""
    import fr.closeout as closeout

    froot = merged(quiet, merge=False)
    journal = _journal(froot)
    found = _entry("f2", "the second finding", "Another.", "finding")
    append_journal_entry(journal, A, found)
    moved = resolution_entry(
        target=found, scope="spec", taken={e.id for e in parse_journal(journal.read_text())},
        created=CREATED, state="out-of-scope", body="later",
    )  # fmt: skip
    append_journal_entry(journal, A, moved)
    quiet.fr_commit("a", "chore(fr): a second finding")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")
    forge = FakeForge()
    real = forge.gh.create_issue

    def second_fails(repo: str, *, title: str, body: str, labels: Any = ()) -> str:
        if "second" in title:
            raise RuntimeError("HTTP 502")
        return real(repo, title=title, body=body, labels=labels)

    forge.gh.create_issue = second_fails  # type: ignore[method-assign]
    monkeypatch.setattr(closeout, "close_out_forge", lambda root: (forge, ""))

    result = _cli(quiet.root, "feature", "--feature", A)

    assert result.exit_code == 1, result.output
    flat = " ".join(result.output.split())
    assert f"filed: spec/{A}/f1 -> https://example.com/{REPO}/issues/1" in flat
    assert f"could not file spec/{A}/f2: HTTP 502" in flat
    assert "nothing recorded on the placement branch" in flat
    assert not _merged(froot).exists()


def test_a_cursor_whose_run_field_is_not_its_file_name_holds(quiet: CleanProduct) -> None:
    """p5-r5: the run id in a printed command comes from the checked file name, never from
    the cursor's own `run:` field (unreviewed branch); a cursor that disagrees holds."""
    from fr.closeout import close_out

    quiet.feature("a")
    froot = quiet.feature_root("a")
    write_spec_side(froot, "a", outcomes=(1,), finding=False)
    cursor = froot / "runs/a/run.yaml"
    cursor.write_text(cursor.read_text().replace(f"run: {A}\n", "run: 'ra; touch pwned'\n"))
    quiet.fr_commit("a", "chore(fr): seed a")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "held"
    assert any(f"{A}.yaml" in h.reason and "names run" in h.reason for h in out.holds), out.holds
    assert not any(";" in c for h in out.holds for c in h.commands)


OLD_RUN = "2026-12-01-feat-a"
"""What the run of feature `a` was called before its branch was converted (#2000)."""


def _converted(product: CleanProduct, name: str, runs: dict[str, str], run_field: str) -> None:
    """Feature *name* as #2000's conversion leaves it: `feature.yaml` records *runs* as its
    runs' old ids and its spec's old name, and its cursor's `run:` field is *run_field* and
    names the spec by its old path below the old root."""
    froot = product.feature_root(name)
    feature = froot / "feature.yaml"
    data = yaml.safe_load(feature.read_text())
    old_spec = f"2026-12-01-{name}"
    formerly = {"features": [f"feat__{name}"], "spec": old_spec, "runs": runs}
    feature.write_text(yaml.safe_dump({**data, "formerly": formerly}, sort_keys=False))
    cursor = froot / f"runs/{name}/run.yaml"
    text = cursor.read_text().replace(f"run: {feature_id_of(name)}\n", f"run: {run_field}\n")
    spec = f"docs/superpowers/specs/{old_spec}-design.md"
    cursor.write_text(text.replace("{spec: spec.md}", f"{{spec: {spec}}}"))


def test_a_converted_run_is_named_by_its_own_run_field_and_closes(
    quiet: CleanProduct,
) -> None:
    """#2000's conversion files a run at `runs/<folder>/run.yaml` and keeps its old id in the
    cursor's `run:` field and in `formerly.runs`: the layout, not the run, names the file, so
    that id is the run's, and the close-out does not hold it as "no run"."""
    from fr.closeout import close_out

    quiet.feature("a")
    write_spec_side(quiet.feature_root("a"), "a", outcomes=(1, 2), finding=False)
    _converted(quiet, "a", {"a": OLD_RUN}, OLD_RUN)
    quiet.fr_commit("a", "chore(fr): seed a, converted")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "closed", out.holds


def test_a_converted_cursor_naming_another_features_old_run_holds(
    quiet: CleanProduct,
) -> None:
    """The safeguard stays: a cursor may carry only the ids its own file has or had. One that
    names the old id another feature records for its run holds, as under `repo`."""
    from fr.closeout import close_out

    quiet.feature("b")
    write_spec_side(quiet.feature_root("b"), "b", outcomes=(1, 2), finding=False)
    _converted(quiet, "b", {"b": "2026-12-01-feat-b"}, "2026-12-01-feat-b")
    quiet.fr_commit("b", "chore(fr): seed b, converted")
    quiet.feature("a")
    write_spec_side(quiet.feature_root("a"), "a", outcomes=(1, 2), finding=False)
    _converted(quiet, "a", {"a": OLD_RUN}, "2026-12-01-feat-b")
    quiet.fr_commit("a", "chore(fr): seed a, naming b's run")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "held"
    assert any("names run '2026-12-01-feat-b'" in h.reason for h in out.holds), out.holds


def test_a_branch_that_records_another_features_run_as_its_own_holds(
    quiet: CleanProduct,
) -> None:
    """`formerly.runs` is on the same unreviewed branch as the cursor: a feature that records
    another feature's old run id as one of its own, and names it, still holds. The id must name
    this cursor wherever it is looked up, not only inside this feature."""
    from fr.closeout import close_out

    theirs = "2026-12-01-feat-b"
    quiet.feature("b")
    write_spec_side(quiet.feature_root("b"), "b", outcomes=(1, 2), finding=False)
    _converted(quiet, "b", {"b": theirs}, theirs)
    quiet.fr_commit("b", "chore(fr): seed b, converted")
    quiet.feature("a")
    write_spec_side(quiet.feature_root("a"), "a", outcomes=(1, 2), finding=False)
    _converted(quiet, "a", {"a": theirs}, theirs)
    quiet.fr_commit("a", "chore(fr): seed a, claiming b's run")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "held"
    assert any(f"names run {theirs!r}" in h.reason for h in out.holds), out.holds


def _run_in_folder_q(product: CleanProduct) -> str:
    """Feature `b`, converted, whose run sits in `runs/q`: the layout lists it as
    `<month>-q`, and its cursor says so. That listed name."""
    listed = f"{feature_id_of('b')[:7]}-q"
    product.feature("b")
    froot = product.feature_root("b")
    write_spec_side(froot, "b", outcomes=(1, 2), finding=False)
    _converted(product, "b", {"q": "2026-12-01-feat-q"}, listed)
    (froot / "runs/q").mkdir(parents=True)
    (froot / "runs/b/run.yaml").rename(froot / "runs/q/run.yaml")
    (froot / "runs/b").rmdir()
    product.fr_commit("b", "chore(fr): seed b, its run in runs/q")
    return listed


def test_a_branch_that_records_another_features_listed_run_name_as_its_own_holds(
    quiet: CleanProduct,
) -> None:
    """A run of another feature is named by the name the layout lists it under, as well as by
    an old id: a feature whose `formerly.runs` records that listed name, and whose cursor names
    it, holds, as it does on `main` (review t8-1)."""
    from fr.closeout import close_out
    from fr.run.cursors import every_cursor

    theirs = _run_in_folder_q(quiet)
    quiet.feature("a")
    write_spec_side(quiet.feature_root("a"), "a", outcomes=(1, 2), finding=False)
    _converted(quiet, "a", {"a": theirs}, theirs)
    quiet.fr_commit("a", "chore(fr): seed a, claiming b's listed run")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "held"
    assert any(f"names run {theirs!r}" in h.reason for h in out.holds), out.holds
    ids = [r for _, r, _ in every_cursor(quiet.root)]
    assert ids.count(theirs) <= 1, ids  # no two cursors answer to one run id
    from fr.gatebackfill.trackers import runs_by_head

    assert theirs not in runs_by_head(quiet.root).get("feat/a", []), "a printed --run of b's"


def test_a_journal_the_local_fr_worktree_lacks_refuses_before_filing(
    quiet: CleanProduct,
) -> None:
    """p5-r6: the finding is on origin's `fr` but the local `fr` worktree is behind it, so
    its deferral cannot be written back: refused, naming the fix, before any issue."""
    from fr.closeout import CloseOutRefused, close_out

    froot = merged(quiet, finding=False, merge=False)
    journal = _journal(froot)
    found = _entry("f1", "the widget log is noisy", "The log repeats itself.", "finding")
    append_journal_entry(journal, A, found)
    moved = resolution_entry(
        target=found, scope="spec", taken={e.id for e in parse_journal(journal.read_text())},
        created=CREATED, state="out-of-scope", body="later",
    )  # fmt: skip
    append_journal_entry(journal, A, moved)
    quiet.fr_commit("a", "chore(fr): the finding")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")
    git(quiet.space.root, "reset", "-q", "--keep", "HEAD~1")  # the local fr lags origin/fr
    forge = FakeForge()

    with pytest.raises(CloseOutRefused, match="behind") as err:
        close_out(quiet.root, feature=A, forge=forge)

    assert "merge --ff-only" in str(err.value)
    assert forge.gh.calls == []
    assert not _merged(froot).exists()


def _plan_run(froot: Path, *, meta_spec: str | None) -> None:
    """Rewrite run `ra` to emit only a plan, whose `_meta.yaml` names *meta_spec*."""
    plan = froot / "plans/p"
    plan.mkdir(parents=True, exist_ok=True)
    meta = "schema_version: 3\n" + (f"spec: {meta_spec}\n" if meta_spec else "")
    (plan / "_meta.yaml").write_text(meta)
    cursor = froot / "runs/a/run.yaml"
    cursor.write_text(
        f"run: {A}\nworkflow: fr-goal@1\nbranch: feat/a\nstarted: '2026-12-01T09:00:00Z'\n"
        "cursor: deliver\nsteps:\n  plan:\n    state: done\n"
        f"    emitted: {{plan: plans/p}}\n  deliver: {{state: done}}\n"
    )


def test_a_run_with_no_emitted_spec_reads_its_plans_spec(quiet: CleanProduct) -> None:
    """p5-r7: a cursor that emitted only the plan is checked against the spec its plan's
    `_meta.yaml` names, as `fr archive`'s outcome hold does."""
    from fr.closeout import close_out

    quiet.feature("a")
    froot = quiet.feature_root("a")
    write_spec_side(froot, "a", outcomes=(1,), finding=False)
    _plan_run(froot, meta_spec=A)
    quiet.fr_commit("a", "chore(fr): seed a")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "held", out
    assert any("step 2" in h.reason for h in out.holds)


def test_a_run_that_names_no_spec_holds(quiet: CleanProduct) -> None:
    """p5-r7: no emitted spec and a plan that names none: held, never "no Test Plan"."""
    from fr.closeout import close_out

    quiet.feature("a")
    froot = quiet.feature_root("a")
    write_spec_side(froot, "a", outcomes=(1, 2), finding=False)
    _plan_run(froot, meta_spec=None)
    quiet.fr_commit("a", "chore(fr): seed a")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "held", out
    assert any(f"run {A} names no spec" in h.reason for h in out.holds), out.holds


def test_a_stealth_close_out_committed_but_not_pushed_is_pushed_by_the_next_call(
    stealthy: CleanProduct,
) -> None:
    """p5-r8: a close-out commit left on the tracking clone (a crash before its push) is
    pushed by the next call, which then answers `already`."""
    from fr.closeout import close_out
    from fr.placement.merged import append_record

    froot = merged(stealthy, finding=False)
    sha = git(stealthy.root, "rev-parse", "origin/main").strip()
    head = git(stealthy.root, "rev-parse", "feat/a").strip()
    append_record(froot, sha, head=head, closeout=True)
    git(stealthy.wt, "add", "-A", "--", ".")
    git(stealthy.wt, "commit", "-qm", "chore(fr): close out feat/a")
    local = git(stealthy.wt, "rev-parse", "HEAD").strip()

    out = close_out(stealthy.root, feature=A, forge=FakeForge())

    assert out.state == "already", out
    bare = Path(git(stealthy.wt, "remote", "get-url", "origin").strip())
    assert git(bare, "rev-parse", stealthy.fr_push[1]).strip() == local


# --- phase 8: what the wave driver reads (R8, R9) -------------------------------------


def test_the_driver_reads_closed_out_only_from_the_close_outs_own_record(
    quiet: CleanProduct,
) -> None:
    from fr.artifacts.view import view_for
    from fr.closeout import close_out, closed_out_at

    merged(quiet, finding=False)
    assert closed_out_at(view_for(quiet.root), "feat/a") is False  # owed, never "archived"
    assert close_out(quiet.root, feature=A, forge=FakeForge()).state == "closed"
    git(quiet.root, "fetch", "-q", "origin")
    assert closed_out_at(view_for(quiet.root), "feat/a") is True


def test_the_close_outs_inputs_change_only_with_the_features_own_files(
    quiet: CleanProduct, pushes: list[str]
) -> None:
    """Review p8-r5: what the driver keys a held close-out's retry on: the newest commit at
    the placement ref touching the feature root or its `after-merge/`; reading it writes
    nothing."""
    from fr.closeout import close_out_inputs_changed

    froot = merged(quiet, outcomes=(1,), finding=False)
    git(quiet.root, "fetch", "-q", "origin")
    head = git(quiet.space.root, "rev-parse", "HEAD")
    first = close_out_inputs_changed(quiet.root, feature=A)
    assert first is not None and git(quiet.space.root, "rev-parse", "HEAD") == head
    assert pushes == []

    journal = _journal(froot)
    step = _entry("test-plan-step-2", "Test Plan step 2: ran", "Step: s\n\nEvidence: it ran")
    append_journal_entry(journal, A, step)
    import time

    time.sleep(1.1)  # committer times have one-second resolution
    quiet.fr_commit("a", "chore(fr): step 2 walked")
    git(quiet.root, "fetch", "-q", "origin")
    later = close_out_inputs_changed(quiet.root, feature=A)
    assert later is not None and later > first


# --- review p8-r3: after the merge, outcomes land in `after-merge/` (R6, R8a) ----------


def _after_journal(name: str) -> str:
    return f"{feature_path(name)}/after-merge/spec-journal.md"


def _frozen(product: CleanProduct) -> list[str]:
    """What `fr` holds of feature `a`, but for `after-merge/`."""
    listed = git(product.root, "ls-tree", f"origin/fr:{A_ROOT}").splitlines()
    return [line for line in listed if not line.endswith("\tafter-merge")]


def test_a_walkers_outcome_after_the_merge_lands_after_the_merge(
    quiet: CleanProduct, pushes: list[str]
) -> None:
    """R8a: a walker records a Test Plan outcome for its merged feature from a checkout that
    acts for it (`fr closeout outcome`). The outcome lands in `after-merge/` on `fr`,
    pushed; the merged feature's own root stays byte-identical (R6: it is frozen)."""
    from fr.closeout import close_out
    from fr.journal import journal_entries

    merged(quiet, outcomes=(1,), finding=False)
    frozen = _frozen(quiet)
    git(quiet.root, "checkout", "-q", "feat/a")  # the checkout acts for the merged feature

    result = _cli(quiet.root, "outcome", "--run", A, "--step", "2", "--ran",
                  "--evidence", "the log is clean")  # fmt: skip

    assert result.exit_code == 0, result.output
    git(quiet.root, "fetch", "-q", "origin")
    assert pushes == ["fr"]
    ledger = git(quiet.root, "show", f"origin/fr:{_after_journal('a')}")
    assert "test-plan-step-2" in ledger and "the log is clean" in ledger
    assert _frozen(quiet) == frozen
    # every reader of this checkout's outcomes folds it after the feature's own
    ids = {e.id for e in journal_entries(quiet.root, "spec", A)}
    assert {"test-plan-step-1", "test-plan-step-2"} <= ids
    # a second record of the same step is refused: the fold already holds it
    again = _cli(quiet.root, "outcome", "--run", A, "--step", "2", "--ran", "--evidence", "x")
    assert again.exit_code == 2 and "already recorded" in again.output

    git(quiet.root, "checkout", "-q", quiet.home)
    out = close_out(quiet.root, feature=A, forge=FakeForge())
    assert out.state == "closed", out  # close_out folds that outcome
    git(quiet.root, "fetch", "-q", "origin")
    assert _frozen(quiet) == frozen


def test_a_ledger_outcome_is_read_after_the_features_frozen_ones(quiet: CleanProduct) -> None:
    """R6's order: the feature's frozen journal first, then its `after-merge/`, so an
    outcome recorded over an owed one is the step's effective outcome."""
    from fr.closeout import close_out

    froot = merged(quiet, outcomes=(1,), finding=False)
    journal = _journal(froot)
    append_journal_entry(journal, A, _entry("test-plan-step-2", "Test Plan step 2 owed",
                                                    "owed", kind="owed"))  # fmt: skip
    quiet.fr_commit("a", "chore(fr): step 2 owed at the merge")
    git(quiet.root, "fetch", "-q", "origin")
    git(quiet.root, "checkout", "-q", "feat/a")
    result = _cli(quiet.root, "outcome", "--run", A, "--step", "2", "--ran", "--evidence",
                  "walked after the merge", "--supersede", "--no-discharge")  # fmt: skip
    assert result.exit_code == 0, result.output
    from fr.journal import journal_entries
    from fr.ops.holds import fold_step_outcomes

    git(quiet.root, "fetch", "-q", "origin")
    assert "test-plan-step-2-2" in git(quiet.root, "show", f"origin/fr:{_after_journal('a')}")
    assert fold_step_outcomes(journal_entries(quiet.root, "spec", A))[2] == "discovery"
    git(quiet.root, "checkout", "-q", quiet.home)
    assert close_out(quiet.root, feature=A, forge=FakeForge()).state == "closed"


# --- lens review: a missing forge and an unreadable record are named, never "none" ------


def test_close_out_here_names_why_there_is_no_forge(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r2: `close_out_here` dropped `close_out_forge`'s reason, so the driver's and
    the walkers' hold said only "no forge"."""
    import fr.closeout
    from fr.closeout import close_out_here

    merged(quiet)
    monkeypatch.setattr(fr.closeout, "close_out_forge", lambda root: (None, "the token expired"))
    out = close_out_here(quiet.root, feature=A)
    assert out.state == "held"
    assert any("the token expired" in h.reason for h in out.holds), out.holds


def test_an_unparseable_merged_record_refuses_rather_than_reading_not_closed_out(
    quiet: CleanProduct,
) -> None:
    """l-errors-r6: an unparseable merged.yaml read as "not closed out", and close_out then
    appended its record to the broken file."""
    from fr.artifacts.view import view_for
    from fr.closeout import CloseOutRefused, close_out, closed_out_at

    froot = merged(quiet, finding=False)
    _merged(froot).parent.mkdir(exist_ok=True)
    _merged(froot).write_text("- merged: [unclosed\n")
    quiet.fr_commit("a", "chore(fr): a broken merged record")
    git(quiet.root, "fetch", "-q", "origin")
    before = _merged(froot).read_bytes()
    with pytest.raises(CloseOutRefused, match="merged"):
        closed_out_at(view_for(quiet.root), "feat/a")
    with pytest.raises(CloseOutRefused, match=f"cannot tell whether {A} was closed out"):
        close_out(quiet.root, feature=A, forge=FakeForge())
    assert _merged(froot).read_bytes() == before


def test_a_ledger_write_whose_push_is_refused_stays_committed(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r1: a ledger commit landed locally and only its push was refused; the write
    was put back, leaving the worktree the reverse of a commit that exists, and a rerun
    recorded the outcome twice. The commit stays and the verb says the push is pending."""
    import fr.git_policy.push as push

    merged(quiet, outcomes=(1,), finding=False)
    git(quiet.root, "checkout", "-q", "feat/a")

    def refused(*a: Any, **k: Any) -> list[str]:
        raise push.PushRefusedError("the remote said no")

    monkeypatch.setattr(push, "_atomic_push", refused)
    result = _cli(quiet.root, "outcome", "--run", A, "--step", "2", "--ran",
                  "--evidence", "the log is clean")  # fmt: skip
    assert result.exit_code == 0, result.output
    assert "fr push" in result.output and "the remote said no" in result.output
    wt = quiet.space.root
    assert git(wt, "status", "--porcelain").strip() == ""  # nothing put back over the commit
    assert "test-plan-step-2" in git(wt, "show", f"HEAD:{_after_journal('a')}")
    again = _cli(quiet.root, "outcome", "--run", A, "--step", "2", "--ran", "--evidence", "x")
    assert again.exit_code == 2 and "already recorded" in again.output


# --- l-docs-accuracy-r1: R7 under quiet, a gate passed with its walks owed --------------

TRACKER = "derio-net/example#7"


def _owed_pass(product: CleanProduct, name: str = "a", gate: str = "tester") -> None:
    """`fr gate pass --walks owed --tracker` as it records the pass under quiet: one entry
    in the merged feature's `after-merge/`, committed and pushed on `fr`."""
    from fr.verification.gate_passes import FILE_NAME, GatePassEntry, appended

    path = product.feature_root(name) / "after-merge" / FILE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = GatePassEntry(gate=gate, walks="owed", tracker=TRACKER, at="2026-12-08T10:00:00Z", pr=5)
    path.write_text(appended(None, entry), encoding="utf-8")
    git(product.wt, "add", "-A", "--", str(path.relative_to(product.wt)))
    git(product.wt, "commit", "-q", "-m", "chore(fr): gate pass")
    git(product.wt, "push", "-q", "origin", "HEAD:fr")
    git(product.root, "fetch", "-q", "origin")


def test_r7_an_owed_gates_steps_are_left_open_and_its_rows_linked_not_held(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R7: a pass whose walks are owed leaves its Test Plan steps open (no hold, nothing
    recorded as run) and links the tracker to each of its rows, which stay walk-owed.
    Quiet's close_out never read the pass and held on every step without an outcome."""
    import fr.closeout
    from fr.closeout import close_out
    from fr.triage.batch_drive_types import GatedRow

    from tests.unit.placement_product import REPO as PRODUCT_REPO
    from tests.unit.placement_product import ROW, _row

    froot = merged(quiet, outcomes=(1,), finding=False, merge=False)  # step 2: tester's
    frag = froot / "acceptance.yaml"
    frag.parent.mkdir(parents=True, exist_ok=True)
    frag.write_text(yaml.safe_dump({"schema_version": 1, "feature": A,
                                    "repo": PRODUCT_REPO,
                                    "rows": [_row(ROW)],
                                    "amendments": []}, sort_keys=False))  # fmt: skip
    quiet.fr_commit("a", "chore(fr): a's row")
    quiet.merge("a")  # the row is frozen with the feature at its merge (R6)
    git(quiet.root, "fetch", "-q", "origin")
    _owed_pass(quiet)
    monkeypatch.setattr(fr.closeout, "_gated_rows",
                        lambda root, branch: (GatedRow(ROW, "tester", False, ()),))  # fmt: skip

    clear_fold_cache()
    out = close_out(quiet.root, feature=A, forge=FakeForge())

    assert out.state == "closed", out
    assert any("step 2" in n and TRACKER in n for n in out.notices), out.notices
    git(quiet.root, "fetch", "-q", "origin")
    journal = git(quiet.root, "show", f"origin/fr:{A_ROOT}/spec-journal.md")
    assert "test-plan-step-2" not in journal  # nothing recorded as run
    ledger = yaml.safe_load(
        git(quiet.root, "show", f"origin/fr:{A_ROOT}/after-merge/acceptance.yaml")
    )
    (link,) = ledger["amendments"]
    assert link["row"] == ROW and TRACKER in link.get("issues", []), link


# --- cut-over 2026-12-12: a step that names a row, recorded after the merge under quiet --


@pytest.mark.parametrize("rows_in", ["a", "rows"], ids=["beside the spec", "another root"])
def test_an_outcome_whose_step_names_a_row_walks_the_row(
    quiet: CleanProduct, pushes: list[str], rows_in: str
) -> None:
    """The spec's path was taken relative to the product checkout, which under quiet does not
    hold it, so it stayed absolute, no row cited it and `--ran` refused every step that names
    a row (the cut-over gate's stage 5). The row may also sit in another feature root: the
    move to quiet files a spec's rows apart from its run."""
    froot = merged(quiet, outcomes=(2,), finding=False, merge=False)
    spec = froot / "spec.md"
    spec.write_text(
        spec.read_text().replace("1. Run the widget", "1. (rows: spins) Run the widget")
        + "\n## Verification\n\nstrategy: none\n- spins: live — only the live widget spins\n"
    )
    quiet.fr_commit("a", "chore(fr): a step that names a row")
    if rows_in != "a":
        quiet.feature(rows_in)
    fragment = quiet.feature_root(rows_in) / "acceptance.yaml"
    fragment.parent.mkdir(parents=True, exist_ok=True)
    fragment.write_text(
        f"schema_version: 2\nfeature: {A}\nrepo: {REPO}\nrows:\n- id: spins\n"
        f"  capability: widget\n  acceptance: It spins.\n  origin: ['spec:{A}#R1']\n"
        "  levels: {}\n  status: walk-owed\n  notes: owed live\n  verify: live\n"
    )
    quiet.fr_commit(rows_in, "chore(fr): the row")
    for name in dict.fromkeys(("a", rows_in)):
        quiet.merge(name)
    git(quiet.root, "fetch", "-q", "origin")
    git(quiet.root, "checkout", "-q", "feat/a")
    pushes.clear()

    result = _cli(quiet.root, "outcome", "--run", A, "--step", "1", "--ran",
                  "--evidence", "it spun")  # fmt: skip

    assert result.exit_code == 0, result.output
    assert "spins: walked" in result.output
    git(quiet.root, "fetch", "-q", "origin")
    assert "test-plan-step-1" in git(quiet.root, "show", f"origin/fr:{_after_journal('a')}")
    ledger = git(quiet.root, "ls-tree", "-r", "--name-only", "origin/fr").split()
    walks = [p for p in ledger if p.endswith("after-merge/acceptance.yaml")]
    assert len(walks) == 1, ledger
    assert "it spun" in git(quiet.root, "show", f"origin/fr:{walks[0]}")


def test_a_feature_directory_that_is_a_link_out_of_the_features_is_refused(
    quiet: CleanProduct, tmp_path: Path
) -> None:
    """Others can push `features/<id>` as a symlink: a close-out reads and writes through
    the directory, so one that leaves the features directory is refused, nothing written."""
    from fr.closeout import CloseOutRefused, close_out

    outside = tmp_path / "outside"
    outside.mkdir()
    link = quiet.feature_root("evil")
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside, target_is_directory=True)
    forge = FakeForge()
    with pytest.raises(CloseOutRefused, match="no feature root"):
        close_out(quiet.root, feature=feature_id_of("evil"), forge=forge)
    assert list(outside.iterdir()) == []
    assert forge.gh.calls == []


def test_a_finding_deferred_after_the_merge_in_a_bare_plans_journal_is_not_filed_again(
    quiet: CleanProduct,
) -> None:
    """A feature born in the clean layout whose cursor emits a bare `plans/p`: the finding its
    plan journal moved out of scope, deferred after the merge in `after-merge/plan-journal-p.md`,
    is read there (as `<fid>--p`) and filed by nobody: the close-out closes, the forge untouched."""
    from fr.closeout import close_out

    quiet.feature("a")
    froot = quiet.feature_root("a")
    write_spec_side(froot, "a", outcomes=(1, 2), finding=False)
    _plan_run(froot, meta_spec=A)
    plan_journal = froot / "plans/p/journal.md"
    found = _entry("f1", "the widget log is noisy", "The log repeats itself.", "finding")
    append_journal_entry(plan_journal, "p", found)
    moved = resolution_entry(
        target=found, scope="plan", taken={"f1"}, created=CREATED,
        state="out-of-scope", body="true, but not this change's",
    )  # fmt: skip
    append_journal_entry(plan_journal, "p", moved)
    quiet.fr_commit("a", "chore(fr): seed a")
    quiet.merge("a")
    after = froot / "after-merge/plan-journal-p.md"
    after.parent.mkdir(exist_ok=True)
    deferred = resolution_entry(
        target=found, scope="plan", taken={"f1", moved.id}, created=CREATED,
        state="deferred", body="Filed by hand as derio-net/x#9.", tracked_by="derio-net/x#9",
    )  # fmt: skip
    append_journal_entry(after, "p", deferred)
    quiet.fr_commit("a", "chore(fr): f1 deferred after the merge")
    git(quiet.root, "fetch", "-q", "origin")
    forge = FakeForge()

    out = close_out(quiet.root, feature=A, forge=forge)

    assert out.state == "closed", [h.reason for h in out.holds]
    assert out.filed == (), out.filed
    assert not [c for c in forge.gh.calls if "issue" in str(c)], forge.gh.calls


# --- the brief hands over to `fr closeout feature` under quiet and stealth (#2148) -----


def _pickup(root: Path, *argv: str):  # type: ignore[no-untyped-def]
    clear_fold_cache()
    return CliRunner().invoke(app, ["pickup", *argv], env={**os.environ, "FR_REPO_ROOT": str(root)})


def _brief(product: CleanProduct) -> str:
    result = _pickup(product.root, "--run", A)
    assert result.exit_code == 0, result.output
    return result.output


def _printed(brief: str, prefix: str) -> list[str]:
    """The command lines of *brief* that start with *prefix*, comments cut."""
    return [
        ln.split("   #")[0].strip() for ln in brief.splitlines() if ln.strip().startswith(prefix)
    ]


def _run_printed(root: Path, command: str):  # type: ignore[no-untyped-def]
    import shlex

    argv = shlex.split(command)
    assert argv[0] == "fr", command
    clear_fold_cache()
    return CliRunner().invoke(app, argv[1:], env={**os.environ, "FR_REPO_ROOT": str(root)})


@pytest.fixture
def forge_here(monkeypatch: pytest.MonkeyPatch) -> FakeForge:
    """The forge `fr closeout feature` finds for the checkout: a fake one."""
    import fr.closeout as closeout

    forge = FakeForge()
    monkeypatch.setattr(closeout, "close_out_forge", lambda root: (forge, ""))
    return forge


def _asks_to_file(brief: str) -> bool:
    return any("yourself" in ln or ln.strip().startswith("file ") for ln in brief.splitlines())


def test_the_quiet_brief_lists_the_findings_above_closeout_feature_and_the_command_closes(
    quiet: CleanProduct, forge_here: FakeForge
) -> None:
    froot = merged(quiet)

    brief = _brief(quiet)

    assert "fr archive" not in brief and not _asks_to_file(brief), brief
    (command,) = _printed(brief, "fr closeout feature")
    assert command == "fr closeout feature --feature feat/a"
    lines = brief.splitlines()
    at = next(i for i, ln in enumerate(lines) if ln.strip().startswith("fr closeout feature"))
    finding = next(i for i, ln in enumerate(lines) if f"spec/{A}/f1" in ln)
    assert finding < at
    assert "files each one as an issue" in brief
    assert "run the same command again" in brief  # the held case

    result = _run_printed(quiet.root, command)

    assert result.exit_code == 0, result.output
    assert "closed out" in result.output
    assert [c for c in forge_here.gh.calls if c[0] == "create_issue"]
    assert _merged(froot).is_file()


def test_a_held_quiet_close_out_closes_once_the_printed_outcome_is_recorded(
    quiet: CleanProduct, forge_here: FakeForge
) -> None:
    froot = merged(quiet, outcomes=(1,), finding=False)
    (command,) = _printed(_brief(quiet), "fr closeout feature")

    held = _run_printed(quiet.root, command)

    assert held.exit_code == 1, held.output
    (outcome,) = [
        ln.strip() for ln in held.output.splitlines()
        if ln.strip().startswith(f"fr closeout outcome --run {A} --step 2 --ran")
    ]  # fmt: skip
    git(quiet.root, "checkout", "-q", "feat/a")  # a checkout that acts for the feature
    recorded = _run_printed(quiet.root, outcome.replace("<what it showed>", "the log read"))
    assert recorded.exit_code == 0, recorded.output
    git(quiet.root, "checkout", "-q", quiet.home)
    git(quiet.root, "fetch", "-q", "origin")

    closed = _run_printed(quiet.root, command)

    assert closed.exit_code == 0, closed.output
    assert "closed out" in closed.output
    assert _merged(froot).is_file()


def test_the_quiet_brief_with_no_tracker_says_the_findings_stay_recorded_and_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.paths import space_for

    repo = make_repo(tmp_path)
    push_quiet_switch(repo, "schema: 1\nplacement: quiet\nforge:\n  issues: off\n")
    git(repo, "checkout", "-q", "-b", "feat/view")
    monkeypatch.chdir(repo)
    product = CleanProduct(repo, space_for(repo))
    froot = merged(product)
    forge = FakeForge()
    import fr.closeout as closeout

    monkeypatch.setattr(closeout, "close_out_forge", lambda root: (forge, ""))

    brief = _brief(product)

    assert "stay recorded" in brief and "no tracker is configured" in brief, brief
    assert "fr archive" not in brief and not _asks_to_file(brief)
    assert "files each one as an issue" not in brief
    (command,) = _printed(brief, "fr closeout feature")
    result = _run_printed(repo, command)
    assert result.exit_code == 0, result.output
    assert forge.gh.writes() == []
    assert _merged(froot).is_file()


def test_the_stealth_brief_hands_over_to_closeout_feature_which_closes(
    stealthy: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.closeout as closeout

    froot = merged(stealthy)
    forge = FakeForge()
    monkeypatch.setattr(closeout, "close_out_forge", lambda root: (forge, ""))

    brief = _brief(stealthy)

    assert "fr archive" not in brief and not _asks_to_file(brief), brief
    assert "stay recorded" in brief
    (command,) = _printed(brief, "fr closeout feature")
    assert command == "fr closeout feature --feature feat/a"
    result = _run_printed(stealthy.root, command)
    assert result.exit_code == 0, result.output
    assert _merged(froot).is_file()


def test_pickup_branch_prints_the_same_command_under_quiet(quiet: CleanProduct) -> None:
    merged(quiet, finding=False)
    result = _pickup(quiet.root, "--branch", "feat/a")
    assert result.exit_code == 0, result.output
    assert _printed(result.output, "fr closeout feature") == [
        "fr closeout feature --feature feat/a"
    ]
    assert "fr archive" not in result.output


def test_a_branch_with_shell_characters_is_quoted_in_the_quiet_brief(quiet: CleanProduct) -> None:
    from fr.run.closeout import branch_closeout_brief

    brief = branch_closeout_brief(quiet.root, "feat/a;x")
    assert "fr closeout feature --feature 'feat/a;x'" in brief


def _branch_brief(product: CleanProduct) -> str:
    result = _pickup(product.root, "--branch", "feat/a")
    assert result.exit_code == 0, result.output
    return result.output


def test_the_quiet_branch_brief_says_that_the_command_files_the_findings(
    quiet: CleanProduct, forge_here: FakeForge
) -> None:
    """`--branch` lists no finding, and the command it prints files them all the same."""
    froot = merged(quiet)

    brief = _branch_brief(quiet)

    assert "the next command files each one as an issue" in brief, brief
    (line,) = [ln for ln in brief.splitlines() if ln.strip().startswith("fr closeout feature")]
    assert "files the out-of-scope findings" in line
    result = _run_printed(quiet.root, line.split("   #")[0].strip())
    assert result.exit_code == 0, result.output
    assert [c for c in forge_here.gh.calls if c[0] == "create_issue"]
    assert _merged(froot).is_file()


def test_the_stealth_branch_brief_says_that_the_findings_stay_recorded(
    stealthy: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.closeout as closeout

    froot = merged(stealthy)
    forge = FakeForge()
    monkeypatch.setattr(closeout, "close_out_forge", lambda root: (forge, ""))

    brief = _branch_brief(stealthy)

    assert "out-of-scope findings stay recorded" in brief, brief
    assert "no tracker is configured" in brief and "files" not in brief
    (command,) = _printed(brief, "fr closeout feature")
    result = _run_printed(stealthy.root, command)
    assert result.exit_code == 0, result.output
    assert forge.gh.writes() == []
    assert _merged(froot).is_file()
