"""The archive hold, owed filing and manual-phase owed (spec 2026-10-11-debt-engine
§E, R19, R21, R22)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.journal.model import (
    JournalEntry,
    append_journal_entry,
    archived_journal_path,
    journal_path,
    open_owed_ids,
    owed_body,
    owed_fields,
    owed_filed_as,
    parse_journal,
)

from tests.unit import test_archive_branch as tb
from tests.unit.acceptance_helpers import write_matrix_fragments
from tests.unit.fakes import FakeGhClient
from tests.unit.test_archive_cmd import _add_plan, _invoke, _repo, _seed

PLAN = "2026-10-11-widget"
SPEC_NAME = "2026-10-11-widget-design.md"
SPEC_SLUG = "2026-10-11-widget"
OWN = "acme/widgets"
MATRIX = "schema_version: 5\norg: acme\nrepo: widgets\nrows: []\n"
TEST_PLAN = "\n## Test Plan\n\n1. Walk the widget live.\n2. Dispatch the weekly job.\n"


def _as_github(repo: Path, slug: str = OWN) -> None:
    """Point `origin`'s configured url at github.com/<slug>, served by the local
    bare repo through `insteadOf` — owed filing takes its identity from the
    configured url only (review p3-r1)."""
    import subprocess

    def git(*a: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *a], check=True, capture_output=True, text=True
        ).stdout.strip()

    bare = git("remote", "get-url", "origin")
    url = f"https://github.com/{slug}.git"
    git("config", f"url.{bare}.insteadOf", url)
    git("remote", "set-url", "origin", url)


class ListingGh(FakeGhClient):
    """A forge double that lists the open issues it holds."""

    def __init__(self, existing: list[dict] | None = None) -> None:
        super().__init__()
        self.listed = existing or []

    def viewer_login(self) -> str:
        return "me"

    def list_issues(self, repo, state, limit, fields=None, labels=None):  # noqa: ANN001, ANN201
        self.calls.append(("list_issues", {"repo": repo, "labels": labels, "limit": limit}))
        held = list(self.listed)
        if labels:
            want = set(labels)
            held = [
                i
                for i in held
                if want <= {x["name"] if isinstance(x, dict) else x for x in i.get("labels", [])}
            ]
        return held[:limit]


def _created(gh: FakeGhClient) -> list[dict]:
    return [kw for name, kw in gh.calls if name == "create_issue"]


def _spec_text(test_plan: str = TEST_PLAN) -> str:
    return (
        f"# Widget\n{test_plan}\n## Implementation Plans\n\n"
        "| Plan | Repo | File | Depends on |\n|---|---|---|---|\n"
        f"| {PLAN} | acme/widgets | `{ARTIFACT_ROOT}/plans/{PLAN}` | — |\n"
    )


def _outcome(n: int, kind: str = "discovery") -> JournalEntry:
    body = (
        owed_body(
            what=f"step {n}",
            why="needs main",
            how="fr journal resolve …",
            key=f"spec:{SPEC_SLUG}#step{n}",
        )
        if kind == "owed"
        else f"Step: step {n}\n\nReason: in CI"
    )
    return JournalEntry(
        kind=kind,  # type: ignore[arg-type]
        scope="spec",
        id=f"test-plan-step-{n}",
        created="2026-10-11T10:00:00+00:00",
        title=f"Test Plan step {n}",
        body=body,
    )


def _plan_repo(tmp_path: Path, *, outcomes: list[JournalEntry], test_plan: str = TEST_PLAN):
    repo = _repo(tmp_path)
    _add_plan(repo, PLAN, ticked=True, spec_name=SPEC_NAME)
    (repo / f"{ARTIFACT_ROOT}/specs" / SPEC_NAME).write_text(_spec_text(test_plan))
    (repo / "docs/acceptance").mkdir(parents=True)
    write_matrix_fragments(repo, MATRIX)
    path = journal_path(repo, "spec", SPEC_SLUG)
    for e in outcomes:
        append_journal_entry(path, SPEC_SLUG, e)
    _seed(repo)
    _as_github(repo)
    return repo


def _archive(monkeypatch, repo: Path, gh: FakeGhClient, *flags: str):  # noqa: ANN001, ANN202
    return _invoke(monkeypatch, repo, gh, ["archive", f"{ARTIFACT_ROOT}/plans/{PLAN}", *flags])


# --- R19: the hold, plan-dir mode -----------------------------------------


def test_plan_dir_archive_holds_a_step_with_no_outcome_and_names_its_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _plan_repo(tmp_path, outcomes=[_outcome(1)])
    result = _archive(monkeypatch, repo, FakeGhClient())
    assert result.exit_code == 2, result.output
    assert (repo / f"{ARTIFACT_ROOT}/plans" / PLAN).is_dir(), "nothing moved"
    assert "step 2" in result.output
    assert f"fr closeout outcome --spec {ARTIFACT_ROOT}/specs/" in result.output
    assert "--step 2" in result.output
    assert "--step 1 " not in result.output


def test_force_does_not_lift_the_outcome_hold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _plan_repo(tmp_path, outcomes=[])
    result = _archive(monkeypatch, repo, FakeGhClient(), "--force")
    assert result.exit_code == 2, result.output
    assert (repo / f"{ARTIFACT_ROOT}/plans" / PLAN).is_dir()


def test_every_step_recorded_archives(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), _outcome(2)])
    result = _archive(monkeypatch, repo, FakeGhClient())
    assert result.exit_code == 0, result.output
    assert not (repo / f"{ARTIFACT_ROOT}/plans" / PLAN).exists()


def test_a_spec_without_a_test_plan_is_never_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _plan_repo(tmp_path, outcomes=[], test_plan="")
    result = _archive(monkeypatch, repo, FakeGhClient())
    assert result.exit_code == 0, result.output


def test_archive_all_skips_a_held_plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _plan_repo(tmp_path, outcomes=[])
    result = _invoke(monkeypatch, repo, FakeGhClient(), ["archive", "--all"])
    assert result.exit_code == 0, result.output
    assert (repo / f"{ARTIFACT_ROOT}/plans" / PLAN).is_dir()
    assert "no recorded outcome" in result.output


# --- R19: the hold, --branch mode -----------------------------------------


def test_branch_archive_holds_a_step_with_no_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tb._base(tmp_path)

    def build(r: Path) -> None:
        tb._plan(r, PLAN, ticked=True, spec=SPEC_NAME)
        tb._write(r, tb.SP / "specs" / SPEC_NAME, _spec_text())

    tb._merged(repo, build)
    result = tb._invoke(monkeypatch, repo, ["archive", "--branch", tb.BRANCH])
    # exit 0 by --branch's "held:" convention — coordinator decision on review p3-r8.
    assert result.exit_code == 0, result.output
    assert f"held: {ARTIFACT_ROOT}/plans/{PLAN}" in result.output
    assert "no recorded outcome" in result.output
    assert "--step 1" in result.output and "--step 2" in result.output
    assert (repo / tb.SP / "plans" / PLAN).is_dir()


# --- R21: owed filing -----------------------------------------------------


def test_open_owed_entries_are_filed_even_under_no_issues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), _outcome(2, "owed")])
    gh = ListingGh()
    result = _archive(monkeypatch, repo, gh, "--no-issues")
    assert result.exit_code == 0, result.output
    (made,) = _created(gh)
    assert made["repo"] == OWN
    assert made["labels"] == frozenset({"fr:owed"})
    assert made["body"].rstrip().endswith(f"<!-- fr-owed:spec:{SPEC_SLUG}#step2 -->")
    assert "step 2" in made["body"] and "fr journal resolve" in made["body"]
    entries = parse_journal(archived_journal_path(repo, "spec", SPEC_SLUG).read_text())
    assert owed_filed_as(entries) == {"test-plan-step-2": f"{OWN}#1"}
    assert open_owed_ids(entries) == ["test-plan-step-2"], "filed is still owed"
    assert any(n == "ensure_labels" for n, _ in gh.calls)


def test_an_open_issue_with_the_owed_marker_is_reused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), _outcome(2, "owed")])
    marker = f"<!-- fr-owed:spec:{SPEC_SLUG}#step2 -->"
    gh = ListingGh(
        [
            {
                "number": 7,
                "url": f"https://github.com/{OWN}/issues/7",
                "body": f"x\n{marker}",
                "author": {"login": "me"},
                "labels": [{"name": "fr:owed"}],
            }
        ]
    )
    result = _archive(monkeypatch, repo, gh)
    assert result.exit_code == 0, result.output
    assert _created(gh) == []
    entries = parse_journal(archived_journal_path(repo, "spec", SPEC_SLUG).read_text())
    assert owed_filed_as(entries) == {"test-plan-step-2": f"{OWN}#7"}


@pytest.mark.parametrize(
    "issue",
    [
        {"author": {"login": "me"}, "labels": []},  # no fr:owed label
        {"author": {"login": "mallory"}, "labels": [{"name": "fr:owed"}]},  # not ours
    ],
    ids=["unlabelled", "other-author"],
)
def test_an_issue_that_is_not_an_owned_owed_issue_is_never_reused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, issue: dict
) -> None:
    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), _outcome(2, "owed")])
    marker = f"<!-- fr-owed:spec:{SPEC_SLUG}#step2 -->"
    gh = ListingGh([{"number": 7, "body": f"x\n{marker}", **issue}])
    result = _archive(monkeypatch, repo, gh)
    assert result.exit_code == 0, result.output
    assert len(_created(gh)) == 1, "a fresh issue is filed instead"
    entries = parse_journal(archived_journal_path(repo, "spec", SPEC_SLUG).read_text())
    assert owed_filed_as(entries) == {"test-plan-step-2": f"{OWN}#1"}


def test_an_owed_issue_by_a_pr_authors_login_is_never_reused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """2026-12-batch-forge-writes R7: `fr archive` keeps trusting only the account it runs
    as, whatever the repo's pr_authors list."""
    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), _outcome(2, "owed")])
    marker = f"<!-- fr-owed:spec:{SPEC_SLUG}#step2 -->"
    gh = ListingGh([{"number": 7, "body": f"x\n{marker}", "author": {"login": "fr-two"},
                     "labels": [{"name": "fr:owed"}]}])  # fmt: skip
    gh.remote_tree[(OWN, ".fr/triage.yaml")] = "pr_authors: [fr-two]\n"
    result = _archive(monkeypatch, repo, gh)
    assert result.exit_code == 0, result.output
    assert len(_created(gh)) == 1, "a fresh issue is filed instead"


def test_an_already_filed_owed_entry_is_not_filed_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.journal.model import resolution_entry

    owed = _outcome(2, "owed")
    filed = resolution_entry(
        target=owed,
        scope="spec",
        taken={owed.id},
        created="2026-10-11T11:00:00+00:00",
        state="open",
        body="filed",
        filed_as=f"{OWN}#3",
    )
    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), owed, filed])
    gh = ListingGh()
    result = _archive(monkeypatch, repo, gh)
    assert result.exit_code == 0, result.output
    assert _created(gh) == []


def test_nothing_is_filed_under_tracking_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), _outcome(2, "owed")])
    prof = repo / ".devcontainer"
    prof.mkdir()
    (prof / "fr-profiles.yaml").write_text(
        "schema_version: 2\nprofiles:\n  dev:\n    purpose: x\ntracking: {type: none}\n"
    )
    gh = ListingGh()
    result = _archive(monkeypatch, repo, gh, "--issues", "all")
    assert result.exit_code == 0, result.output
    assert _created(gh) == []
    entries = parse_journal(archived_journal_path(repo, "spec", SPEC_SLUG).read_text())
    assert open_owed_ids(entries) == ["test-plan-step-2"]
    assert owed_filed_as(entries) == {}


# --- R22: a held manual phase ---------------------------------------------

MANUAL_PHASE = """schema_version: 2
phase:
  number: 2
  title: Walk it live
  tag: manual
  depends_on: [1]
  tracking_issue: null
  files: []
tasks:
  - number: 1
    title: Walk
    steps:
      - id: P2.T1.S1
        text: Walk the widget
state:
  steps:
    P2.T1.S1:
      state: " "
      ticked_at: null
      note: null
  completion:
    at: null
    note: null
    observed_prs: []
"""


def _manual_repo(tmp_path: Path) -> Path:
    repo = _repo(tmp_path)
    plan = _add_plan(repo, PLAN, ticked=True)
    (plan / "02.yaml").write_text(MANUAL_PHASE)
    (repo / "docs/acceptance").mkdir(parents=True)
    write_matrix_fragments(repo, MATRIX)
    _seed(repo)
    _as_github(repo)
    return repo


def _off_default(repo: Path) -> None:
    import subprocess

    subprocess.run(["git", "-C", str(repo), "switch", "-q", "-c", "feat/x"], check=True)


def test_a_manual_phase_skipped_under_all_writes_and_files_its_owed_entry_idempotently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _manual_repo(tmp_path)
    _off_default(repo)
    gh = ListingGh()
    result = _invoke(monkeypatch, repo, gh, ["archive", "--all"])
    assert result.exit_code == 0, result.output
    assert (repo / f"{ARTIFACT_ROOT}/plans" / PLAN).is_dir()
    entries = parse_journal(journal_path(repo, "plan", PLAN).read_text())
    owed = [e for e in entries if e.kind == "owed"]
    assert [e.id for e in owed] == ["manual-phase-2"]
    assert owed[0].phase == 2
    assert owed_fields(owed[0])["owed_key"] == f"plan:{PLAN}#p2"
    (made,) = _created(gh)
    assert made["body"].rstrip().endswith(f"<!-- fr-owed:plan:{PLAN}#p2 -->")
    assert owed_filed_as(entries) == {"manual-phase-2": f"{OWN}#1"}

    again = _invoke(monkeypatch, repo, gh, ["archive", "--all"])
    assert again.exit_code == 0, again.output
    entries = parse_journal(journal_path(repo, "plan", PLAN).read_text())
    assert [e.id for e in entries if e.kind == "owed"] == ["manual-phase-2"]
    assert len(_created(gh)) == 1, "a re-run files nothing new"


def test_a_single_plan_refusal_records_no_owed_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _manual_repo(tmp_path)
    _off_default(repo)
    gh = ListingGh()
    result = _archive(monkeypatch, repo, gh)
    assert result.exit_code == 2, result.output
    assert not journal_path(repo, "plan", PLAN).exists()
    assert _writes(gh) == []


def test_a_hold_on_the_default_branch_says_what_it_would_record_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    def porcelain() -> tuple[str, str]:
        def out(*a: str) -> str:
            return subprocess.run(
                ["git", "-C", str(repo), *a], check=True, capture_output=True, text=True
            ).stdout

        return out("status", "--porcelain"), out("diff", "--cached")

    repo = _manual_repo(tmp_path)  # HEAD is main, which origin/main names
    before = porcelain()
    gh = ListingGh()
    result = _invoke(monkeypatch, repo, gh, ["archive", "--all"])
    assert result.exit_code == 0, result.output
    assert f"would record owed: plan:{PLAN}#p2 — " in result.output
    assert porcelain() == before
    assert not journal_path(repo, "plan", PLAN).exists()
    assert _writes(gh) == []


def _porcelain(repo: Path) -> tuple[str, str]:
    import subprocess

    def out(*a: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *a], check=True, capture_output=True, text=True
        ).stdout

    return out("status", "--porcelain"), out("diff", "--cached")


def test_a_hold_whose_default_ref_cannot_be_read_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """super-fr#1486: with no readable default ref fr cannot tell whether HEAD is the
    default branch, and R8's write is the unsafe side — it would stage an owed entry on
    what may be `main`. Unknown previews, as on the default branch."""
    import fr.git

    repo = _manual_repo(tmp_path)  # HEAD is main
    # The archive fetches origin, which would restore deleted remote refs: unreadable
    # is answered where fr reads it.
    monkeypatch.setattr(fr.git, "remote_default_ref", lambda _root: None)
    before = _porcelain(repo)
    gh = ListingGh()
    result = _invoke(monkeypatch, repo, gh, ["archive", "--all"])
    assert result.exit_code == 0, result.output
    assert f"would record owed: plan:{PLAN}#p2 — " in result.output
    assert "cannot tell whether HEAD is the default branch" in result.output
    assert _porcelain(repo) == before
    assert not journal_path(repo, "plan", PLAN).exists()
    assert _writes(gh) == []


def test_a_dry_run_whose_default_ref_cannot_be_read_matches_the_real_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """super-fr#1486, review: `--dry-run` pins the real checkout's answer onto its
    scratch copy. Pinned through the folding reader, "cannot tell" became False and the
    preview staged an owed entry the real run does not write."""
    import fr.git

    repo = _manual_repo(tmp_path)
    monkeypatch.setattr(fr.git, "remote_default_ref", lambda _root: None)
    before = _porcelain(repo)
    result = _invoke(monkeypatch, repo, ListingGh(), ["archive", "--all", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "cannot tell whether HEAD is the default branch" in result.output
    assert f"would record owed: plan:{PLAN}#p2 — " in result.output
    assert "journals/plans" not in result.output  # the preview stages no journal
    assert _porcelain(repo) == before


def test_a_hold_where_git_cannot_answer_is_a_preview_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """super-fr#1486: `GitUnavailableError` from the default-branch read used to escape
    `_write_manual_owed`, which calls it outside its `try`."""
    import fr.git
    from fr.git import GitUnavailableError

    repo = _manual_repo(tmp_path)
    _off_default(repo)

    def unavailable(_root: Path, _ref: str) -> bool:
        raise GitUnavailableError("git: not found")

    monkeypatch.setattr(fr.git, "on_default_branch", unavailable)
    before = _porcelain(repo)
    gh = ListingGh()
    result = _invoke(monkeypatch, repo, gh, ["archive", "--all"])
    assert result.exception is None or isinstance(result.exception, SystemExit), result.output
    assert result.exit_code == 0, result.output
    assert f"would record owed: plan:{PLAN}#p2 — " in result.output
    assert _porcelain(repo) == before
    assert not journal_path(repo, "plan", PLAN).exists()


def _branch_with_manual_phase(tmp_path: Path) -> Path:
    """A merged branch whose plan holds an unticked `[manual]` phase; HEAD is left on
    the housekeeping branch `tb._squash_merge` stands in."""
    repo = tb._base(tmp_path)

    def build(r: Path) -> None:
        plan = tb._plan(r, PLAN, ticked=True)
        (plan / "02.yaml").write_text(MANUAL_PHASE)

    tb._merged(repo, build)
    return repo


def test_branch_hold_on_the_default_branch_says_what_it_would_record_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    repo = _branch_with_manual_phase(tmp_path)
    # a merged `--branch` close-out may run on the default branch itself
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "main"], check=True)
    subprocess.run(["git", "-C", str(repo), "reset", "-q", "--hard", "origin/main"], check=True)

    def state() -> tuple[str, str]:
        def out(*a: str) -> str:
            return subprocess.run(
                ["git", "-C", str(repo), *a], check=True, capture_output=True, text=True
            ).stdout

        return out("status", "--porcelain"), out("diff", "--cached")

    before = state()
    result = tb._invoke(monkeypatch, repo, ["archive", "--branch", tb.BRANCH])
    assert result.exit_code == 0, result.output
    assert f"would record owed: plan:{PLAN}#p2 — " in result.output
    assert state() == before
    assert not journal_path(repo, "plan", PLAN).exists()


def test_branch_hold_off_the_default_branch_records_the_owed_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _branch_with_manual_phase(tmp_path)
    result = tb._invoke(monkeypatch, repo, ["archive", "--branch", tb.BRANCH])
    assert result.exit_code == 0, result.output
    assert "would record owed" not in result.output
    entries = parse_journal(journal_path(repo, "plan", PLAN).read_text())
    assert [e.id for e in entries if e.kind == "owed"] == ["manual-phase-2"]


# --- R19: the close-out brief lists the steps -----------------------------


def test_the_closeout_brief_lists_each_step_with_its_command(tmp_path: Path) -> None:
    from fr.run.closeout import RunExtras, branch_closeout_brief

    repo = _plan_repo(tmp_path, outcomes=[_outcome(1)])
    brief = branch_closeout_brief(
        repo,
        "feat/widget",
        run_extras=RunExtras(
            run_id="2026-10-11-feat-widget",
            pr=None,
            spec_path=f"{ARTIFACT_ROOT}/specs/{SPEC_NAME}",
            plan_path=f"{ARTIFACT_ROOT}/plans/{PLAN}",
            has_test_plan=True,
            out_of_scope=[],
            test_plan_steps=[(2, "Dispatch the weekly job.")],
        ),
    )
    assert "step 2: Dispatch the weekly job." in brief
    assert "fr closeout outcome --run 2026-10-11-feat-widget --step 2" in brief


# --- review p3-r1 / p3-r3 -------------------------------------------------


def test_a_matrix_naming_another_repo_files_nothing_anywhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), _outcome(2, "owed")])
    write_matrix_fragments(repo, "schema_version: 5\norg: mallory\nrepo: x\nrows: []\n")
    import subprocess

    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "commit",
            "-qam",
            "retarget",
        ],
        check=True,
    )
    gh = ListingGh()
    result = _archive(monkeypatch, repo, gh)
    assert result.exit_code == 0, result.output
    assert [n for n, _ in gh.calls if n in ("create_issue", "ensure_labels")] == []
    assert "mallory/x" in result.output and OWN in result.output
    entries = parse_journal(archived_journal_path(repo, "spec", SPEC_SLUG).read_text())
    assert owed_filed_as(entries) == {} and open_owed_ids(entries) == ["test-plan-step-2"]


def test_an_outcome_left_uncommitted_on_the_default_branch_is_a_clean_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    repo = _plan_repo(tmp_path, outcomes=[])
    monkeypatch.chdir(repo)
    from fr.cli import app
    from typer.testing import CliRunner

    spec = f"{ARTIFACT_ROOT}/specs/{SPEC_NAME}"
    # `fr closeout outcome` refuses on the default branch (R6), so the outcome is left
    # uncommitted by a detached HEAD, which it may record on and fr never commits on;
    # the operator then goes back to the default branch with the journal still dirty
    # (l-tests-r3: real git, no stubbed default-branch answer).
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "--detach"], check=True)
    for step, flag, text in (("1", "--na", "--reason"), ("2", "--na", "--reason")):
        res = CliRunner().invoke(
            app, ["closeout", "outcome", "--spec", spec, "--step", step, flag, text, "in CI"]
        )
        assert res.exit_code == 0, res.output
        assert "uncommitted" in res.output
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "main"], check=True)
    before = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True
    ).stdout
    result = _archive(monkeypatch, repo, FakeGhClient())
    assert result.exit_code == 2, result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert f"{ARTIFACT_ROOT}/journals/specs/{SPEC_SLUG}.md holds uncommitted" in result.output
    assert (repo / f"{ARTIFACT_ROOT}/plans" / PLAN).is_dir()
    assert (repo / f"{ARTIFACT_ROOT}/specs" / SPEC_NAME).is_file()
    after = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True
    ).stdout
    assert after == before, "nothing moved"


def test_the_spec_sweep_reports_a_journal_it_cannot_move_as_a_note(tmp_path: Path) -> None:
    from fr.archive import spec_archive_sweep

    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), _outcome(2)])
    import shutil

    shutil.move(
        str(repo / f"{ARTIFACT_ROOT}/plans" / PLAN),
        str(repo / f"{ARTIFACT_ROOT}/implemented/plans" / PLAN),
    )
    journal = journal_path(repo, "spec", SPEC_SLUG)
    import subprocess

    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "rm", "-q", "--cached", str(journal)], check=True)
    sweep = spec_archive_sweep(repo, None)
    assert [m.dst.name for m in sweep.moves] == [SPEC_NAME]
    assert any("journal stayed live" in n for n in sweep.notes), sweep.notes


# --- R12/R13: owed reuse by label, fail closed --------------------------------

_WRITES = ("create_issue", "ensure_labels", "comment_issue", "edit_issue_state")


def _writes(gh: FakeGhClient) -> list[str]:
    return [n for n, _ in gh.calls if n in _WRITES]


def _owed_issue(number: int, marker_key: str) -> dict:
    return {
        "number": number,
        "url": f"https://github.com/{OWN}/issues/{number}",
        "body": f"x\n<!-- fr-owed:{marker_key} -->",
        "author": {"login": "me"},
        "labels": [{"name": "fr:owed"}],
    }


def _ends(tmp_path: Path):  # noqa: ANN202
    from fr.archive_followups import OwedEnd

    return [
        OwedEnd(
            scope="plan",
            slug="p",
            id=f"e{i}",
            key=f"plan:p#e{i}",
            title=f"t{i}",
            what="w",
            how="h",
            path=tmp_path / "j.md",
        )
        for i in (1, 2)
    ]


def test_owed_reuse_finds_the_marker_past_the_unlabelled_backlog(tmp_path: Path) -> None:
    from fr.archive_followups import file_owed_ends

    crowd = [
        {"number": n, "body": "b", "author": {"login": "me"}, "labels": []} for n in range(100, 350)
    ]
    gh = ListingGh([*crowd, _owed_issue(7, "plan:p#e1")])
    out = file_owed_ends(tmp_path, _ends(tmp_path)[:1], gh, OWN)
    assert [(f.ref, f.reused) for f in out] == [(f"{OWN}#7", True)]
    # The label is ensured once before the loop; the reused issue gets no create.
    assert _writes(gh) == ["ensure_labels"]


def test_a_listing_at_its_limit_files_nothing_and_names_the_limit(tmp_path: Path) -> None:
    from fr.archive_followups import OWED_LIST_LIMIT, file_owed_ends

    full = [_owed_issue(n, f"plan:other#e{n}") for n in range(1, OWED_LIST_LIMIT + 1)]
    gh = ListingGh(full)
    out = file_owed_ends(tmp_path, _ends(tmp_path), gh, OWN)
    assert len(out) == 2 and all(f.ref is None for f in out)
    assert all(str(OWED_LIST_LIMIT) in (f.error or "") and "limit" in (f.error or "") for f in out)
    assert _writes(gh) == []


def test_a_listing_that_raises_files_nothing_and_names_the_error(tmp_path: Path) -> None:
    from fr.archive_followups import file_owed_ends

    class Boom(ListingGh):
        def list_issues(self, *a, **k):  # noqa: ANN002, ANN003, ANN201
            raise RuntimeError("rate limited")

    gh = Boom()
    out = file_owed_ends(tmp_path, _ends(tmp_path), gh, OWN)
    assert all(f.ref is None and "RuntimeError: rate limited" in (f.error or "") for f in out)
    assert _writes(gh) == []


def test_a_forge_that_cannot_list_issues_files_nothing(tmp_path: Path) -> None:
    from fr.archive_followups import file_owed_ends
    from fr.ghclient import UnsupportedForgeOperation

    class NoList(ListingGh):
        def list_issues(self, *a, **k):  # noqa: ANN002, ANN003, ANN201
            raise UnsupportedForgeOperation("list_issues", "glab")

    gh = NoList()
    out = file_owed_ends(tmp_path, _ends(tmp_path), gh, OWN)
    assert all(f.ref is None and f.unsupported for f in out)
    assert all("cannot list issues" in (f.error or "") for f in out)
    assert _writes(gh) == []


def test_archive_says_a_forge_that_cannot_list_issues_keeps_owed_in_the_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.ghclient import UnsupportedForgeOperation

    class NoList(ListingGh):
        def list_issues(self, *a, **k):  # noqa: ANN002, ANN003, ANN201
            raise UnsupportedForgeOperation("list_issues", "glab")

    repo = _plan_repo(tmp_path, outcomes=[_outcome(1), _outcome(2, "owed")])
    gh = NoList()
    result = _archive(monkeypatch, repo, gh, "--no-issues")
    assert result.exit_code == 0, result.output
    assert "cannot list issues by label: owed actions stay in the journal" in result.output
    assert _writes(gh) == []
    entries = parse_journal(archived_journal_path(repo, "spec", SPEC_SLUG).read_text())
    assert owed_filed_as(entries) == {}
