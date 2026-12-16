"""The collected close-out engine (spec 2026-10-14-exit-gates R15, R16, §E).

`fr triage batch closeout` closes out every landed, ungated batch in ONE session and
ONE housekeeping PR. Per batch, in order: verify-merge, the Test Plan outcomes of a
passed gate (`--ran`, the gate-pass comment as evidence), `fr archive --branch <b>
--no-issues`, and the issues a passed gate's rows cite closed (never a narrowed one),
`fr:awaiting-live` removed. A batch whose archive holds is reset, named and never
recorded. The engine is driven here through a fake worktree and a fake forge: no git,
no `fr` process, no network.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.triage.batch_closeout import (
    MIGRATION_SUBJECT,
    Member,
    closeout_title,
    collected_branch,
    execute,
    member_steps,
    next_collected,
    owned_stale,
    plan_lines,
    step_ranges,
)
from fr.triage.gitseam import Checkout

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import _home

__all__ = ["_home", "clean_quiet"]


REPO = "derio-net/super-fr"
DAY = date(2026, 10, 14)
BRANCH = "chore/closeout-2026-10-14-1"
EVIDENCE = "https://github.com/derio-net/super-fr/pull/101#issuecomment-55"


@dataclass
class FakeTree:
    """The scratch worktree: each `fr` call answers from *codes* (by the verb), every
    call recorded; commits and resets are recorded too."""

    codes: dict[tuple[str, str], int] = field(default_factory=dict)  # (verb, branch) -> code
    outs: dict[tuple[str, str], str] = field(default_factory=dict)  # (verb, branch) -> words
    calls: list[list[str]] = field(default_factory=list)
    sha: int = 0
    resets: list[str] = field(default_factory=list)
    squashed: list[tuple[str, str]] = field(default_factory=list)
    pushed: list[str] = field(default_factory=list)
    changed: bool = True
    stale: list[str] = field(default_factory=list)  # live artifacts a migration would move
    moves: dict[str, list[str] | None] = field(default_factory=dict)  # branch -> archive's moves
    committed: list[tuple[list[str], str]] = field(default_factory=list)

    def stale_artifacts(self) -> list[str]:
        return list(self.stale)

    def archive_moves(self, branch: str, default_ref: str) -> list[str] | None:
        assert default_ref == "origin/main"
        return self.moves.get(branch, [])

    def commit_paths(self, paths: list[str], message: str) -> str | None:
        self.committed.append((list(paths), message))
        self.sha += 1
        return f"sha{self.sha}"

    def head(self) -> str:
        return f"sha{self.sha}"

    def run_fr(self, args: list[str]) -> tuple[int, str]:
        self.calls.append(list(args))
        verb = args[0] if args[0] != "isolation" else "verify-merge"
        if args[0] == "closeout":
            verb = "outcome"
        branch = args[args.index("--branch") + 1] if "--branch" in args else ""
        code = self.codes.get((verb, branch), 0)
        if code == 0:
            self.sha += 1
        default = f"{verb} held for {branch}\nlast line of why"
        return code, "" if code == 0 else self.outs.get((verb, branch), default)

    def reset_hard(self, sha: str) -> None:
        self.resets.append(sha)

    def squash_all(self, base: str, message: str) -> str | None:
        self.squashed.append((base, message))
        return "squashed" if self.changed else None

    def push(self, branch: str, *, force: bool = False) -> None:
        self.pushed.append(branch)


@dataclass
class FakeForge:
    created: list[dict[str, Any]] = field(default_factory=list)
    closed: list[tuple[str, int]] = field(default_factory=list)
    unlabelled: list[tuple[str, int, frozenset[str]]] = field(default_factory=list)

    def pr_create(self, repo: str, *, head: str, base: str, title: str, body: str) -> int:
        self.created.append({"repo": repo, "head": head, "base": base, "title": title,
                             "body": body})  # fmt: skip
        return 900

    def close_issue(self, repo: str, number: int, comment: str) -> None:
        self.closed.append((repo, number))

    def edit_issue_labels(
        self, repo: str, number: int, *, add: frozenset[str], remove: frozenset[str]
    ) -> None:
        self.unlabelled.append((repo, number, remove))


HOLDS: list[tuple[str, str]] = []


def _run(members: list[Member], tree: FakeTree, forge: FakeForge,
         unreadable: tuple[tuple[str, str], ...] = ()) -> tuple[Any, list[Any]]:  # fmt: skip
    recorded: list[tuple[str, str]] = []
    HOLDS.clear()
    result = execute(
        members, tree=tree, forge=forge, repo=REPO, default="main", branch=BRANCH,
        record=lambda bid, branch: recorded.append((bid, branch)),
        hold=lambda bid, why: HOLDS.append((bid, why)), say=lambda _l: None,
        unreadable=unreadable,
    )  # fmt: skip
    return result, recorded


PLAIN = Member(batch="a", branch="feat/batch-a", run="r-a")
GATED = Member(
    batch="g", branch="feat/batch-g", run="r-g", passed=("tester",), evidence=EVIDENCE,
    missing=(1, 2, 3, 5), closes=(f"{REPO}#7", f"{REPO}#8"),
)  # fmt: skip
DEBUG = Member(batch="d", branch="fix/batch-d", run=None)


# ------------------------------------------------------------------ naming


def test_the_collected_branch_names_its_day_and_number() -> None:
    assert collected_branch(DAY, 1) == BRANCH
    assert next_collected(["chore/closeout-2026-10-14-1", "chore/closeout-2026-10-14-3",
                           "chore/closeout-2026-10-13-9", "chore/archive-x"], DAY) == 4  # fmt: skip
    assert next_collected([], DAY) == 1


def test_step_ranges_fold_consecutive_numbers() -> None:
    assert step_ranges([1, 2, 3, 5]) == ["1-3", "5"]
    assert step_ranges([4]) == ["4"]
    assert step_ranges([]) == []


# ------------------------------------------------------------------- the steps


def test_a_plain_batch_runs_verify_merge_then_the_archive_with_no_issues() -> None:
    argv = [s.argv for s in member_steps(PLAIN, "main")]
    assert argv == [
        (
            "isolation",
            "verify-merge",
            "--repo",
            ".",
            "--branch",
            "feat/batch-a",
            "--default-branch",
            "main",
        ),
        ("archive", "--branch", "feat/batch-a", "--no-issues"),
    ]


def test_a_passed_gated_batch_records_its_missing_outcomes_as_ran_with_the_comment() -> None:
    steps = member_steps(GATED, "main")
    outcomes = [s.argv for s in steps if s.kind == "outcome"]
    assert outcomes == [
        ("closeout", "outcome", "--run", "r-g", "--step", "1-3", "--ran", "--evidence", EVIDENCE),
        ("closeout", "outcome", "--run", "r-g", "--step", "5", "--ran", "--evidence", EVIDENCE),
    ]
    assert [s.kind for s in steps] == ["verify-merge", "outcome", "outcome", "archive"]


def test_an_ungated_batch_records_no_outcome_even_with_steps_missing() -> None:
    held = Member(batch="h", branch="feat/batch-h", run="r-h", missing=(1,))
    assert "outcome" not in [s.kind for s in member_steps(held, "main")]


def test_a_debug_batch_with_no_run_still_closes_out() -> None:
    assert [s.kind for s in member_steps(DEBUG, "main")] == ["verify-merge", "archive"]


def test_without_yes_the_plan_lists_each_batchs_steps() -> None:
    lines = plan_lines([PLAIN, GATED], BRANCH, "main")
    text = "\n".join(lines)
    assert BRANCH in lines[0]
    assert "a: fr isolation verify-merge" in text
    assert "a: fr archive --branch feat/batch-a --no-issues" in text
    assert "g: fr closeout outcome --run r-g --step 1-3 --ran --evidence" in text
    assert f"g: Closes {REPO}#7 when the PR merges" in text


# --------------------------------------------------------------------- execute


def test_one_commit_one_branch_one_pr_and_every_event_names_that_branch() -> None:
    tree, forge = FakeTree(), FakeForge()
    result, recorded = _run([PLAIN, GATED, DEBUG], tree, forge)

    assert len(tree.squashed) == 1 and tree.squashed[0][0] == "sha0"
    assert tree.pushed == [BRANCH]
    assert [c["head"] for c in forge.created] == [BRANCH]
    assert forge.created[0]["base"] == "main"
    assert forge.created[0]["title"] == closeout_title(BRANCH, ["a", "g", "d"])
    assert recorded == [("a", BRANCH), ("g", BRANCH), ("d", BRANCH)]
    assert result.pr == 900 and result.done == ("a", "g", "d") and result.held == ()


def test_p6_r8_issues_close_at_merge_through_the_pr_body_never_at_pr_open() -> None:
    from fr.triage.batch_closeout import closes_from_body, members_from_body

    tree, forge = FakeTree(), FakeForge()
    _run([PLAIN, GATED], tree, forge)

    assert forge.closed == [] and forge.unlabelled == []  # nothing closes before the merge
    body = forge.created[0]["body"]
    assert closes_from_body(body) == (f"{REPO}#7", f"{REPO}#8")
    assert members_from_body(body) == ("a", "g")


def test_a_batch_whose_archive_holds_moves_nothing_and_gets_no_event() -> None:
    held = Member(batch="h", branch="feat/batch-h", run="r-h", missing=(1,))
    tree = FakeTree(codes={("archive", "feat/batch-h"): 2})
    forge = FakeForge()
    result, recorded = _run([PLAIN, held], tree, forge)

    assert tree.resets == ["sha2"]  # back to where h started: after a's two steps
    assert [b for b, _ in result.held] == ["h"]
    assert "last line of why" in result.held[0][1]
    assert recorded == [("a", BRANCH)]
    assert HOLDS == [("h", result.held[0][1])]  # p6-r2: a durable hold, not silence


def test_an_unverified_merge_holds_the_batch() -> None:
    tree = FakeTree(codes={("verify-merge", "feat/batch-a"): 1})
    result, recorded = _run([PLAIN], tree, FakeForge())

    assert [b for b, _ in result.held] == ["a"] and recorded == []
    assert tree.pushed == [] and tree.squashed == []  # nothing left: no commit, no PR


def test_an_unresolvable_merged_branch_does_not_hold_the_batch() -> None:
    """verify-merge exits 2 when the merged branch is gone everywhere (deleted at
    merge): that disproves nothing, so the close-out goes on."""
    tree = FakeTree(codes={("verify-merge", "feat/batch-a"): 2},
                    outs={("verify-merge", "feat/batch-a"):
                          "error: cannot resolve branch ref 'feat/batch-a' (neither local nor "
                          "origin/feat/batch-a)."})  # fmt: skip
    result, recorded = _run([PLAIN], tree, FakeForge())
    assert result.done == ("a",) and recorded == [("a", BRANCH)]


def test_p6_r7_any_other_verify_merge_exit_2_never_closes_the_batch_out() -> None:
    """p6-r7, refined by p6b-r9: not closed out, and not a durable hold either (an exit 2
    other than the gone branch is no proof the merge is wrong): owed, and reported."""
    key = ("verify-merge", "feat/batch-a")
    tree = FakeTree(codes={key: 2}, outs={key: "error: multiple workspaces"})
    result, recorded = _run([PLAIN], tree, FakeForge())
    assert recorded == [] and result.held == () and HOLDS == []
    assert [b for b, _ in result.skipped] == ["a"]
    assert "multiple workspaces" in result.skipped[0][1]


def test_p6b_r9_only_a_deterministic_step_failure_is_a_durable_hold() -> None:
    tree = FakeTree(codes={("verify-merge", "feat/batch-a"): 1, ("outcome", ""): 1})
    gated = Member(batch="g", branch="feat/batch-g", run="r-g", passed=("tester",),
                   evidence=EVIDENCE, missing=(1,))  # fmt: skip
    result, _ = _run([PLAIN, gated], tree, FakeForge())
    assert [b for b, _ in result.held] == ["a"]  # verify-merge exit 1: deterministic
    assert [b for b, _ in result.skipped] == ["g"]  # an outcome step's failure: transient


def test_p6_r4_an_unreadable_batch_is_held_and_the_rest_close_out() -> None:
    tree, forge = FakeTree(), FakeForge()
    result, recorded = _run([PLAIN], tree, forge, unreadable=(("u", "cannot be read: boom"),))
    assert recorded == [("a", BRANCH)] and result.pr == 900
    assert HOLDS == [("u", "cannot be read: boom")]


def test_every_batch_holding_opens_no_pr() -> None:
    tree = FakeTree(codes={("archive", "feat/batch-a"): 2})
    forge = FakeForge()
    result, recorded = _run([PLAIN], tree, forge)
    assert forge.created == [] and recorded == [] and result.pr is None


@pytest.mark.parametrize("narrowed", [f"{REPO}#8", "Derio-Net/Super-FR#8"])
def test_a_narrowed_issue_is_never_closed(narrowed: str) -> None:
    from fr.triage.batch_closeout import issues_to_close

    assert issues_to_close((f"{REPO}#7", f"{REPO}#8"), narrowed=[narrowed]) == (f"{REPO}#7",)


# --------------------------------------------- the default branch's read (ledger)


def _closeout_repo(tmp_path: Any) -> Any:
    """`_ledger_repo`, plus a Test Plan with step 1 recorded and a spec-journal decision
    narrowing #8."""
    from fr.journal.model import JournalEntry, append_journal_entry, journal_path

    from tests.unit.test_triage_exit_gates_drive import _git, _ledger_repo

    checkout = _ledger_repo(tmp_path, walked=True)
    clone = checkout.path
    _git(clone, "checkout", "--quiet", "--", ".")
    spec = clone / f"{ARTIFACT_ROOT}/specs/s.md"
    spec.write_text(spec.read_text() + "\n## Test Plan\n\n1. One.\n2. Two.\n3. Three.\n")
    journal = journal_path(clone, "spec", "s")
    for entry in (
        JournalEntry(kind="discovery", scope="spec", id="test-plan-step-1",
                     created="2026-10-14T00:00:00+00:00", title="Test Plan step 1: ran"),
        JournalEntry(kind="decision", scope="spec", id="narrow", gate="owner",
                     created="2026-10-14T00:00:00+00:00", title="narrowed",
                     narrows=("#8",)),
    ):  # fmt: skip
        append_journal_entry(journal, "s", entry)
    _git(clone, "add", ".")
    _git(clone, "commit", "--quiet", "-m", "test plan")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")
    return checkout


def test_the_closeout_read_names_the_run_missing_steps_rows_and_narrowed_issues(
    tmp_path: Any,
) -> None:
    from fr.triage.ledger import closeout_read

    read = closeout_read(_closeout_repo(tmp_path), "origin/main", "feat/batch-b1", REPO)

    assert read.run == "r1"
    assert read.missing == (2, 3)
    assert [r.id for r in read.rows] == ["r-live"]
    assert read.narrowed == (f"{REPO}#8",)


def test_a_branch_no_run_names_reads_no_run(tmp_path: Any) -> None:
    from fr.triage.ledger import closeout_read

    assert closeout_read(_closeout_repo(tmp_path), "origin/main", "fix/x", REPO).run is None


def test_gh1569_an_archive_refused_only_by_the_migration_gate_is_transient_never_a_hold() -> None:
    """`fr archive` refused over stale artifacts a release will migrate: still owed."""
    from fr.artifacts.trigger import STALE_REFUSAL

    refusal = (f"fr: artifacts in /x {STALE_REFUSAL}\n  HEAD is main\n  detail\n"
               "  apply:    fr migrate artifacts --yes\n")  # fmt: skip
    assert STALE_REFUSAL in refusal
    from fr.triage.batch_closeout import release_pending

    assert release_pending("archive", 2, refusal)
    assert not release_pending("archive", 1, refusal)
    assert not release_pending("verify-merge", 2, refusal)
    assert not release_pending("archive", 2, "fr archive: Test Plan step 2 has no outcome")


def test_gh1569_a_batch_whose_archive_awaits_a_release_is_skipped_never_held() -> None:
    from fr.artifacts.trigger import STALE_REFUSAL

    refusal = f"fr: artifacts in /x {STALE_REFUSAL}\n  apply:    fr migrate artifacts --yes"
    tree = FakeTree(codes={("archive", "feat/batch-a"): 2},
                    outs={("archive", "feat/batch-a"): refusal})  # fmt: skip
    result, recorded = _run([PLAIN], tree, FakeForge())
    assert HOLDS == [] and recorded == []
    ((bid, why),) = result.skipped
    assert bid == "a" and "waits for the release" in why


def test_gh1569_only_the_gates_own_first_line_counts_never_the_sentence_echoed_later() -> None:
    from fr.artifacts.trigger import STALE_REFUSAL
    from fr.triage.batch_closeout import release_pending

    echoed = f"fr archive: plan title 'x {STALE_REFUSAL}' has no outcome\n"
    assert not release_pending("archive", 2, echoed)
    assert not release_pending(
        "archive", 2, f"something first\nfr: artifacts in /x {STALE_REFUSAL}"
    )


# ----------------------------------------- R16: the migration commit before the archive


def _member(batch: str) -> Member:
    return Member(batch=batch, branch=f"feat/batch-{batch}", run=f"r-{batch}")


RUN_A = f"{ARTIFACT_ROOT}/runs/r-a.yaml"
PLAN_A = f"{ARTIFACT_ROOT}/plans/plan-a/_meta.yaml"
JOURNAL_A = f"{ARTIFACT_ROOT}/journals/plans/plan-a.md"
OTHER = f"{ARTIFACT_ROOT}/runs/r-other.yaml"
SPEC_A = f"{ARTIFACT_ROOT}/specs/2026-10-01-spec-a-design.md"  # stem `<slug>-design`
FRAGMENT = "docs/acceptance/features/2026-10-01-spec-a-design.yaml"  # the archive never moves it
MOVES_A = [RUN_A, f"{ARTIFACT_ROOT}/plans/plan-a", JOURNAL_A, SPEC_A]


def test_the_stale_artifacts_the_archive_moves_are_migrated_as_their_own_commit_first() -> None:
    member = _member("a")
    tree = FakeTree(stale=[RUN_A, PLAN_A, JOURNAL_A, SPEC_A, FRAGMENT, OTHER],
                    moves={"feat/batch-a": MOVES_A})  # fmt: skip
    result, _ = _run([member], tree, FakeForge())
    migrate = tree.calls[0]
    # the spec file (stem `<slug>-design`) is migrated; the acceptance fragment, which the
    # archive never moves, and OTHER, which no member archives, are not
    assert migrate == ["migrate", "artifacts", "--yes", "--path", RUN_A, "--path", PLAN_A,
                       "--path", JOURNAL_A, "--path", SPEC_A]  # fmt: skip
    assert tree.committed == [([RUN_A, PLAN_A, JOURNAL_A, SPEC_A], MIGRATION_SUBJECT)]
    assert tree.calls[1][:2] == ["isolation", "verify-merge"]  # the archive steps come after
    # the archive is squashed onto the migration commit, which therefore stays a commit
    assert tree.squashed[0][0] == "sha2" and result.pr == 900


def test_nothing_stale_runs_no_migration_and_no_extra_commit() -> None:
    tree = FakeTree(stale=[OTHER], moves={"feat/batch-a": MOVES_A})
    _run([_member("a")], tree, FakeForge())
    assert not any(c[0] == "migrate" for c in tree.calls) and tree.committed == []
    assert tree.squashed[0][0] == "sha0"


def test_a_member_whose_archive_moves_cannot_be_read_migrates_nothing_of_it() -> None:
    tree = FakeTree(stale=[RUN_A], moves={"feat/batch-a": None})
    _run([_member("a")], tree, FakeForge())
    assert not any(c[0] == "migrate" for c in tree.calls)


def test_a_refused_migration_is_undone_and_the_archive_goes_on_as_it_would() -> None:
    tree = FakeTree(stale=[RUN_A], codes={("migrate", ""): 2}, moves={"feat/batch-a": MOVES_A})
    said: list[str] = []
    result = execute(
        [_member("a")], tree=tree, forge=FakeForge(), repo=REPO, default="main",
        branch=BRANCH, record=lambda b, br: None, hold=lambda b, w: None, say=said.append,
    )  # fmt: skip
    assert tree.resets[0] == "sha0" and tree.committed == []
    assert any("not migrated before the archive" in line for line in said)
    assert result.pr == 900  # the archive still ran; if it needs the migration it holds


def test_owned_stale_is_the_archives_move_set_exactly_and_a_plan_folder_covers_its_files() -> None:
    assert owned_stale(
        [RUN_A, PLAN_A, JOURNAL_A, SPEC_A, FRAGMENT, f"{ARTIFACT_ROOT}/runs/r-ab.yaml",
         f"{ARTIFACT_ROOT}/runs/r-a.records/x.yaml", f"{ARTIFACT_ROOT}/plans/plan-ab/_meta.yaml"],
        MOVES_A,
    ) == [RUN_A, PLAN_A, JOURNAL_A, SPEC_A]  # fmt: skip


def test_gh1569_only_a_stale_artifact_the_closeouts_own_migration_leaves_alone_is_waited_for() -> (
    None
):
    """R16 migrates what the archive moves; the rest still makes `fr archive` refuse."""
    from fr.triage.batch_closeout import unowned_stale

    stale = [f"{ARTIFACT_ROOT}/runs/r.yaml", f"{ARTIFACT_ROOT}/plans/p/_meta.yaml",
             f"{ARTIFACT_ROOT}/runs/other.yaml"]  # fmt: skip
    moves = [[f"{ARTIFACT_ROOT}/runs/r.yaml"], [f"{ARTIFACT_ROOT}/plans/p"]]
    assert unowned_stale(stale, moves) == [f"{ARTIFACT_ROOT}/runs/other.yaml"]
    assert unowned_stale(stale[:2], moves) == []
    assert unowned_stale(stale, [[f"{ARTIFACT_ROOT}/runs/r.yaml"], None]) is None


# ------------------------- spec 2026-12-03 R7: a pass whose walks are owed records no run


def _owed_member(walks_owed: bool) -> Member:
    from fr.triage.batch_drive_types import GatedRow

    return Member(
        batch="o", branch="feat/batch-o", run="r-o", passed=("ops-post", "tester"),
        evidence=EVIDENCE, missing=(1, 2, 3, 4),
        step_gates=((1, "tester"), (2, "tester"), (3, "ops-post")),
        owed=(("tester", "derio-net/example#7"),) if walks_owed else (),
        rows=(GatedRow("r-walk", "tester", False, (f"{REPO}#3",)),
              GatedRow("r-ops", "ops-post", True)),
        feature="s",
    )  # fmt: skip


def test_an_owed_gate_records_no_ran_outcome_for_its_steps_and_links_its_tracker() -> None:
    steps = member_steps(_owed_member(True), "main")
    outcomes = [s.argv for s in steps if s.kind == "outcome"]
    # steps 1-2 are the tester's (owed); 3 is devops'; 4, untagged, falls to devops (the
    # effective gate of an untagged step when the run holds devops)
    assert outcomes == [
        ("closeout", "outcome", "--run", "r-o", "--step", "3-4", "--ran", "--evidence", EVIDENCE),
    ]
    links = [s.argv for s in steps if s.kind == "link"]
    assert links == [
        ("acceptance", "set-status", "--id", "r-walk", "--issue", "derio-net/example#7",
         "--feature", "s"),
    ]  # fmt: skip
    assert [s.kind for s in steps] == ["verify-merge", "outcome", "link", "archive"]


def test_a_ran_gate_records_every_missing_step_as_today() -> None:
    outcomes = [s.argv for s in member_steps(_owed_member(False), "main") if s.kind == "outcome"]
    assert outcomes == [
        ("closeout", "outcome", "--run", "r-o", "--step", "1-4", "--ran", "--evidence", EVIDENCE),
    ]


def test_a_row_already_citing_the_tracker_gets_no_second_link() -> None:
    from dataclasses import replace

    from fr.triage.batch_drive_types import GatedRow

    m = replace(_owed_member(True), rows=(GatedRow("r-walk", "tester", False,
                                                   ("derio-net/example#7",)),))  # fmt: skip
    assert [s for s in member_steps(m, "main") if s.kind == "link"] == []


def test_the_gate_pass_read_returns_the_comment_url_and_each_parsed_pass() -> None:
    from fr.triage.batch_closeout import gate_pass_read
    from fr.verification.labels import GatePass, gate_pass_comment

    from tests.unit.fakes import FakeGhClient

    fake = FakeGhClient()
    fake.issue_comments[(REPO, 9)] = [
        {"id": 11, "body": "unrelated"},
        {"id": 12, "body": gate_pass_comment("tester", "n", walks="owed",
                                             tracker="derio-net/example#7")},
        {"id": 13, "body": gate_pass_comment("ops-post", "n")},
    ]  # fmt: skip
    for c in fake.issue_comments[(REPO, 9)]:
        c["author"] = fake.comment_author
    url, passes = gate_pass_read(fake, "github.com", REPO, 9, ("ops-post", "tester"), _facts())
    assert url == f"https://github.com/{REPO}/pull/9#issuecomment-12"
    assert passes == (GatePass("tester", "owed", "derio-net/example#7"), GatePass("ops-post"))
    none_url, none = gate_pass_read(fake, "github.com", REPO, 9, ("tester@prod",), _facts())
    assert (none_url, none) == (f"https://github.com/{REPO}/pull/9", ())


def test_the_closeout_read_names_each_missing_steps_gate_tag(tmp_path: Any) -> None:
    from fr.triage.ledger import closeout_read

    from tests.unit.test_triage_exit_gates_drive import _git

    checkout = _closeout_repo(tmp_path)
    clone = checkout.path
    spec = clone / f"{ARTIFACT_ROOT}/specs/s.md"
    spec.write_text(spec.read_text().replace("2. Two.", "2. [tester] Two."))
    _git(clone, "commit", "--quiet", "-am", "tag")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")
    read = closeout_read(checkout, "origin/main", "feat/batch-b1", REPO)
    assert read.missing == (2, 3)
    assert read.step_gates == ((2, "tester"),)
    assert read.feature == "s"


def _facts() -> Any:
    from fr.triage.model import Facts

    return Facts(schema=14, scope="derio-net--super-fr", kind="repo",
                 collected_at="2026-11-17T00:00:00+00:00", repos=[REPO], issues=[])  # fmt: skip


def test_p4_r4_a_strangers_gate_pass_marker_sets_neither_evidence_nor_walks() -> None:
    from fr.triage.batch_closeout import gate_pass_read
    from fr.verification.labels import GatePass, gate_pass_comment

    from tests.unit.fakes import FakeGhClient

    fake = FakeGhClient()
    fake.issue_comments[(REPO, 9)] = [
        {"id": 11, "author": "stranger", "association": "NONE",
         "body": gate_pass_comment("tester", "n")},  # planted: reads walks=ran
        {"id": 12, "author": fake.comment_author,
         "body": gate_pass_comment("tester", "n", walks="owed", tracker="derio-net/example#7")},
        {"id": 13, "author": "maintainer", "association": "MEMBER",
         "body": gate_pass_comment("ops-post", "n")},
    ]  # fmt: skip
    url, passes = gate_pass_read(fake, "github.com", REPO, 9, ("ops-post", "tester"), _facts())
    assert url == f"https://github.com/{REPO}/pull/9#issuecomment-12"
    assert passes == (GatePass("tester", "owed", "derio-net/example#7"), GatePass("ops-post"))


def test_p4_r9_owed_comes_from_the_latest_comment_or_the_ledger_record() -> None:
    from fr.triage.batch_closeout import owed_gates
    from fr.verification.labels import GatePass

    owed = GatePass("tester", "owed", "derio-net/example#7")
    assert owed_gates([owed, GatePass("tester")]) == ()  # a later pass ran its walks
    assert owed_gates([GatePass("tester"), owed]) == (("tester", "derio-net/example#7"),)
    # forge.comments off: no comment at all, the ledger record says owed
    assert owed_gates([], [("ops-post", "derio-net/example#9")]) == (
        ("ops-post", "derio-net/example#9"),
    )


def test_p4_r9_the_closeout_read_takes_owed_walks_from_what_was_recorded_after_the_merge(
    clean_quiet: CleanProduct,
) -> None:
    from fr.triage.ledger import _ledger_owed

    clean_quiet.feature("batch-b1")

    def owed(text: str) -> tuple[tuple[str, str], ...]:
        clean_quiet.write("batch-b1", {"after-merge/gate-passes.yaml": text})
        return _ledger_owed(Checkout(clean_quiet.root).view(), "feat/batch-b1")

    assert _ledger_owed(Checkout(clean_quiet.root).view(), "feat/batch-b1") == ()
    assert owed(
        "schema_version: 1\npasses:\n"
        "  - {gate: tester, walks: owed, tracker: derio-net/example#7, at: x, pr: 5}\n"
        "  - {gate: ops-post, walks: owed, tracker: derio-net/example#8, at: x, pr: 5}\n"
        "  - {gate: ops-post, walks: ran, at: y, pr: 5}\n"
    ) == (("tester", "derio-net/example#7"),)
    with pytest.raises(Exception, match="cannot be read"):
        owed("passes: nope\n")
