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
from fr.placement.merged import MergedPr
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_merged import Product, _home, stealthy
from tests.unit.test_placement_quiet import push_quiet_switch

__all__ = ["_home", "stealthy"]

QUIET_FILING = "schema: 1\nplacement: quiet\n"
"""A quiet switch that leaves the forge's issues and labels on, so findings are filed."""


@pytest.fixture
def quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Product:
    from fr.artifacts.paths import space_for

    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET_FILING)
    git(repo, "checkout", "-q", "-b", "feat/view")
    monkeypatch.chdir(repo)
    space = space_for(repo)
    assert space.placement == "quiet"
    return Product(repo, space)


REPO = "derio-net/widgets"
ME = "fr-bot"
CREATED = "2026-12-01T10:00:00+00:00"


def _spec_name(name: str) -> str:
    return f"2026-12-01-{name}-design.md"


def _slug(name: str) -> str:
    return f"2026-12-01-{name}"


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
                    nothing_step: bool = False) -> None:  # fmt: skip
    """The spec, its journal (outcomes, one out-of-scope finding) and the run cursor of
    feature *name* below *froot*: the same relative layout under every placement."""
    spec = froot / KIND_DIRS["spec"] / _spec_name(name)
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(_spec_text(nothing_step=nothing_step))
    journal = froot / KIND_DIRS["journal-specs"] / f"{_slug(name)}.md"
    append_journal_entry(journal, _slug(name), _entry("seed", "seed"))
    for n in outcomes:
        append_journal_entry(
            journal,
            _slug(name),
            _entry(
                f"test-plan-step-{n}",
                f"Test Plan step {n}: ran",
                f"Step: s\n\nEvidence: it ran {n}",
            ),  # fmt: skip
        )
    if finding:
        found = _entry("f1", "the widget log is noisy", "The log repeats itself.", "finding")
        append_journal_entry(journal, _slug(name), found)
        moved = resolution_entry(
            target=found, scope="spec", taken={"seed", "f1"}, created=CREATED,
            state="out-of-scope", body="true, but not this change's",
        )  # fmt: skip
        append_journal_entry(journal, _slug(name), moved)
    run = froot / KIND_DIRS["run"] / f"r{name}.yaml"
    run.parent.mkdir(parents=True, exist_ok=True)
    run.write_text(
        f"run: r{name}\nworkflow: fr-goal@1\nbranch: feat/{name}\n"
        "started: '2026-12-01T09:00:00Z'\ncursor: deliver\nsteps:\n  brainstorm:\n"
        f"    state: done\n    emitted: {{spec: {KIND_DIRS['spec']}/{_spec_name(name)}}}\n"
        "  deliver: {state: done}\n"
    )


def merged(product: Product, name: str = "a", *, outcomes: tuple[int, ...] = (1, 2),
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


def _remote_refs(product: Product) -> list[str]:
    origin = Path(git(product.ops, "remote", "get-url", "origin").strip())
    return git(origin, "for-each-ref", "--format=%(refname)").split()


def _origin_fr(product: Product) -> str:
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
    quiet: Product, pushes: list[str]
) -> None:
    from fr.closeout import close_out

    froot = merged(quiet)
    journal = froot / KIND_DIRS["journal-specs"] / f"{_slug('a')}.md"
    before_outcomes = journal.read_text().count("test-plan-step-")
    fr_before = _origin_fr(quiet)
    forge = FakeForge()

    out = close_out(quiet.root, feature="feat__a", forge=forge)

    assert out.state == "closed", out
    assert out.notices == (), out
    # (a) nothing new for the steps already recorded
    assert journal.read_text().count("test-plan-step-") == before_outcomes
    # (b) the out-of-scope finding is filed through the forge port, and deferred to it
    (created,) = [c for c in forge.gh.calls if c[0] == "create_issue"]
    assert created[1][1] == "the widget log is noisy"
    assert "<!-- fr:journal spec/2026-12-01-a/f1 -->" in created[1][2]
    assert [u for _, u in out.filed] == [f"https://example.com/{REPO}/issues/1"]
    entries = parse_journal(journal.read_text())
    assert any(e.tracked_by == out.filed[0][1] for e in entries)
    # (c) the merged record, as `fr archive --branch` appends it
    sha = git(quiet.root, "rev-parse", "origin/main").strip()
    assert yaml.safe_load((froot / "merged.yaml").read_text())[0]["merged"] == sha
    # (d) one push of fr, one commit, nothing on the product remote
    assert pushes == ["fr"]
    fr_after = _origin_fr(quiet)
    assert git(quiet.space.root, "rev-list", "--count", f"{fr_before}..{fr_after}").strip() == "1"
    refs = _remote_refs(quiet)
    assert not [r for r in refs if "chore/archive-" in r or "chore/closeout-" in r], refs
    assert git(quiet.space.root, "status", "--porcelain").strip() == ""


def test_a_second_close_out_changes_nothing_and_says_so(quiet: Product, pushes: list[str]) -> None:
    from fr.closeout import close_out

    merged(quiet)
    forge = FakeForge()
    assert close_out(quiet.root, feature="feat__a", forge=forge).state == "closed"
    head = git(quiet.space.root, "rev-parse", "HEAD")
    writes = len(forge.gh.writes())
    pushes.clear()

    again = close_out(quiet.root, feature="feat__a", forge=forge)

    assert again.state == "already"
    assert git(quiet.space.root, "rev-parse", "HEAD") == head
    assert pushes == []
    assert len(forge.gh.writes()) == writes
    result = _cli(quiet.root, "feature", "--feature", "feat__a")
    assert result.exit_code == 0, result.output
    assert "already closed out" in result.output
    assert git(quiet.space.root, "rev-parse", "HEAD") == head


def test_the_feature_may_be_named_by_its_branch(quiet: Product) -> None:
    from fr.closeout import close_out

    merged(quiet, finding=False)
    assert close_out(quiet.root, feature="feat/a", forge=FakeForge()).state == "closed"


def test_an_unmerged_feature_is_refused_and_nothing_is_written(quiet: Product) -> None:
    from fr.closeout import CloseOutRefused, close_out

    froot = merged(quiet, merge=False)
    head = git(quiet.space.root, "rev-parse", "HEAD")
    forge = FakeForge()
    with pytest.raises(CloseOutRefused, match="not merged"):
        close_out(quiet.root, feature="feat__a", forge=forge)
    assert not (froot / "merged.yaml").exists()
    assert git(quiet.space.root, "rev-parse", "HEAD") == head
    assert forge.gh.calls == []


@pytest.mark.parametrize("bad", ["../x", "feat__a/../../b", ".git", "", ".."])
def test_a_feature_id_that_is_not_one_path_segment_is_refused(quiet: Product, bad: str) -> None:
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
        close_out(repo, feature="feat__a", forge=FakeForge())


# --- task 2: a held close-out is loud (R9) -------------------------------------------


def test_a_step_with_no_outcome_holds_the_close_out(quiet: Product, pushes: list[str]) -> None:
    from fr.closeout import close_out

    froot = merged(quiet, outcomes=(1,))
    head = git(quiet.space.root, "rev-parse", "HEAD")
    forge = FakeForge()

    out = close_out(quiet.root, feature="feat__a", forge=forge)

    assert out.state == "held"
    (hold,) = out.holds
    assert "step 2" in hold.reason and "Read the log." in hold.reason
    assert any(c.startswith("fr closeout outcome --run ra --step 2 ") for c in hold.commands)
    assert not (froot / "merged.yaml").exists()
    assert git(quiet.space.root, "rev-parse", "HEAD") == head
    assert pushes == [] and forge.gh.calls == []


def test_the_verb_exits_non_zero_with_each_reason_when_held(quiet: Product) -> None:
    froot = merged(quiet, outcomes=())

    result = _cli(quiet.root, "feature", "--feature", "feat__a")

    assert result.exit_code == 1, result.output
    flat = " ".join(result.output.split())
    assert "step 1" in flat and "step 2" in flat
    assert "fr closeout outcome --run ra --step 1 --ran" in flat
    assert "closed out" not in flat
    assert not (froot / "merged.yaml").exists()


def test_an_unreadable_journal_holds_rather_than_reading_no_outcomes(quiet: Product) -> None:
    from fr.closeout import close_out

    quiet.feature("a")
    froot = quiet.feature_root("a")
    write_spec_side(froot, "a", outcomes=(1, 2), finding=False)
    journal = froot / KIND_DIRS["journal-specs"] / f"{_slug('a')}.md"
    journal.write_text(
        journal.read_text()
        + f"\n<!-- fr:journal kind=bogus scope=spec id=x created={CREATED} -->\n### x · bogus · t\n"
    )
    quiet.fr_commit("a", "chore(fr): seed a")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")

    out = close_out(quiet.root, feature="feat__a", forge=FakeForge())

    assert out.state == "held"
    assert not (froot / "merged.yaml").exists()


def test_a_finding_the_forge_cannot_file_holds_the_close_out(quiet: Product) -> None:
    from fr.closeout import close_out

    froot = merged(quiet)
    forge = FakeForge()

    def refuse(*a: Any, **k: Any) -> str:
        raise RuntimeError("HTTP 502")

    forge.gh.create_issue = refuse  # type: ignore[method-assign]

    out = close_out(quiet.root, feature="feat__a", forge=forge)

    assert out.state == "held"
    assert any("HTTP 502" in h.reason for h in out.holds)
    assert not (froot / "merged.yaml").exists()


def test_findings_with_no_forge_hold_the_close_out(quiet: Product) -> None:
    from fr.closeout import close_out

    froot = merged(quiet)
    out = close_out(quiet.root, feature="feat__a", forge=None)
    assert out.state == "held"
    assert any("forge" in h.reason for h in out.holds)
    assert not (froot / "merged.yaml").exists()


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
    write_spec_side(repo, name, outcomes=(1, 2), finding=True)
    state = _read_any_version((repo / KIND_DIRS["run"] / f"r{name}.yaml").read_text())
    assert state is not None
    gh = FakeGh()
    try:
        require_forge(repo, "issues", "labels")
    except ForgeQuietError:
        assert archive_issue_args(repo, state) == ["--no-issues"]
        return gh.writes()
    args = archive_issue_args(repo, state)
    assert args[0] == "--issues", args
    listed = af.open_ends(repo, [("spec", _slug(name))])
    chosen, refused = af.select(listed, args[1], repo)
    assert not refused
    af.file_open_ends(repo, chosen, gh, REPO)  # type: ignore[arg-type]
    return gh.writes()


def test_quiet_files_findings_exactly_as_the_repo_close_out_files_them(
    quiet: Product, tmp_path: Path
) -> None:
    from fr.closeout import close_out

    froot = merged(quiet)
    forge = FakeForge()

    out = close_out(quiet.root, feature="feat__a", forge=forge)

    assert out.state == "closed", out
    expected = _repo_filing(tmp_path)
    assert [c[0] for c in expected] == ["ensure_labels", "create_issue"]
    assert forge.gh.writes() == expected
    assert [q for q, _ in out.filed] == ["spec/2026-12-01-a/f1"]
    assert (froot / "merged.yaml").is_file()


def test_stealth_files_findings_as_the_repo_close_out_does_with_issues_off(
    stealthy: Product, tmp_path: Path
) -> None:
    """Stealth sets `forge.issues: off` itself (nothing of fr reaches the target, R24), and
    the `repo` close-out under that setting files nothing and leaves the findings in the
    journal: so does the stealth close-out, and it says so (decision p5-stealth-issues)."""
    from fr.closeout import close_out

    froot = merged(stealthy)
    forge = FakeForge()

    out = close_out(stealthy.root, feature="feat__a", forge=forge)

    assert out.state == "closed", out
    assert forge.gh.writes() == _repo_filing(tmp_path, issues="off") == []
    assert out.filed == ()
    assert any("stay in the journal" in n and "forge.issues" in n for n in out.notices)
    assert (froot / "merged.yaml").is_file()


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


def _tree_bytes(product: Product, rel_dirs: tuple[str, ...]) -> dict[str, bytes]:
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
    quiet: Product, repriced: list[str]
) -> None:
    from fr.closeout import close_out

    froot_a = quiet.feature_root("a")
    quiet.feature("a")
    write_spec_side(froot_a, "a", outcomes=(1, 2), finding=True)
    (froot_a / KIND_DIRS["usage"]).mkdir(parents=True)
    (froot_a / KIND_DIRS["usage"] / "ra.yaml").write_text(_usage_text("ra"))
    quiet.fr_commit("a", "chore(fr): seed a")
    froot_b = merged(quiet, "b")
    (froot_b / KIND_DIRS["usage"]).mkdir(parents=True)
    (froot_b / KIND_DIRS["usage"] / "rb.yaml").write_text(_usage_text("rb"))
    ledger_b = quiet.space.root / "ledger" / "feat__b"
    ledger_b.mkdir(parents=True)
    (ledger_b / "gate-passes.yaml").write_text("[]\n")
    git(quiet.wt, "add", "-A", "--", "features", "ledger")
    git(quiet.wt, "commit", "-qm", "chore(fr): b's usage and ledger")
    git(quiet.wt, "push", "-q", "origin", "HEAD:fr")
    quiet.merge("a")
    git(quiet.root, "fetch", "-q", "origin")
    b_dirs = ("features/feat__b", "ledger/feat__b")
    before = _tree_bytes(quiet, b_dirs)
    usage_a = (froot_a / KIND_DIRS["usage"] / "ra.yaml").read_text()

    out = close_out(quiet.root, feature="feat__a", forge=FakeForge())

    assert out.state == "closed", out
    assert repriced == ["ra"]  # a's run is repriced, b's is never read
    assert (froot_a / KIND_DIRS["usage"] / "ra.yaml").read_text() != usage_a
    changed = git(quiet.space.root, "show", "--name-only", "--format=", "HEAD").split()
    assert changed and all(c.startswith("features/feat__a/") for c in changed), changed
    assert f"features/feat__a/{KIND_DIRS['usage']}/ra.yaml" in changed
    assert _tree_bytes(quiet, b_dirs) == before


def test_repricing_from_bs_workspace_writes_below_a_only(
    quiet: Product, repriced: list[str]
) -> None:
    from fr.usage.backfill import refresh_archived

    froot_a = quiet.feature_root("a")
    quiet.feature("a")
    write_spec_side(froot_a, "a", outcomes=(1, 2), finding=False)
    (froot_a / KIND_DIRS["usage"]).mkdir(parents=True)
    (froot_a / KIND_DIRS["usage"] / "ra.yaml").write_text(_usage_text("ra"))
    quiet.fr_commit("a", "chore(fr): seed a")
    quiet.merge("a")
    merged(quiet, "b", finding=False, merge=False)
    git(quiet.root, "checkout", "-q", "feat/b")  # b's workspace
    b_dirs = ("features/feat__b",)
    before = _tree_bytes(quiet, b_dirs)

    report = refresh_archived(quiet.root, os.environ)

    assert [p.resolve() for p in report.refreshed] == [
        (froot_a / KIND_DIRS["usage"] / "ra.yaml").resolve()
    ]
    assert _tree_bytes(quiet, b_dirs) == before


def test_a_record_committed_but_not_pushed_is_pushed_by_the_next_call(
    quiet: Product, pushes: list[str]
) -> None:
    """An earlier close-out whose push was refused left its commit on local `fr` (or a
    `fr archive --branch` did): the next call pushes it and writes nothing new."""
    from fr.closeout import close_out

    merged(quiet, finding=False)
    assert git(quiet.root, "rev-parse", "origin/fr") == git(quiet.space.root, "rev-parse", "HEAD")
    from fr.placement.merged import append_record

    sha = git(quiet.root, "rev-parse", "origin/main").strip()
    append_record(quiet.feature_root("a"), sha, (git(quiet.root, "rev-parse", "feat/a").strip(),))
    git(quiet.space.root, "add", "-A", "--", "features/feat__a")
    git(quiet.space.root, "commit", "-qm", "chore(fr): record a merged")
    head = git(quiet.space.root, "rev-parse", "HEAD").strip()

    out = close_out(quiet.root, feature="feat__a", forge=FakeForge())

    assert out.state == "already"
    assert pushes == ["fr"]
    assert _origin_fr(quiet) == head
