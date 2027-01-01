"""The landing baseline of a merged PR (spec 2026-12-batch-landing-evidence R3-R6, R10): the
placement branch's commit when the PR merged, from a push log, under quiet and stealth; the merge
commit under `repo`. Every repo here is a local sandbox with a bare origin; the push log is a
fake over the sandbox's own commits, so nothing reaches a network."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS
from fr.gh import GhError
from fr.ghclient import HeadChange, UnsupportedForgeOperation
from fr.placement.pushlog import PushLog, PushLogCutError
from fr.run.model import RunState, dump_run_state
from fr.triage.baseline import (
    Baseline,
    LandedPr,
    Unknown,
    find_baseline,
    forge_url,
    log_source,
    push_log,
)
from fr.triage.gitseam import Checkout
from fr.triage.model import BaselineRecord

from tests.unit.placement_product import (
    Product,
    _home,
    calendar,
    converted_id_of,
    quiet,
    stealthy,
)
from tests.unit.settings_repo import git, make_repo
from tests.unit.test_triage_ledger_quiet import BRANCH, _put, quiet_feature

__all__ = ["_home", "calendar", "quiet", "stealthy"]

ZERO = "0" * 40
HEAD = "h" * 40
MERGE = "m" * 40


def _stamp(minute: int) -> str:
    return f"2026-12-20T10:{minute:02d}:00Z"


def _fr_commits(root: Path) -> list[str]:
    """The pushed `fr` branch's commits, oldest first."""
    out = git(root, "rev-list", "--first-parent", "--reverse", "origin/fr")
    return out.split()


def _log_of(commits: list[str]) -> list[HeadChange]:
    """A push log of *commits* pushed one a minute from 10:00, newest first."""
    befores = [ZERO, *commits[:-1]]
    return [
        HeadChange(_stamp(n), before, after, False)
        for n, (before, after) in enumerate(zip(befores, commits, strict=True))
    ][::-1]


def _pr(merged_at: str | None, *, head: str = HEAD, merge: str = MERGE) -> LandedPr:
    return LandedPr("t/t", 9, BRANCH, head, merge, merged_at)


def _later(product: Product) -> None:
    """One more commit of feature `a` on `origin/fr`, after the landing."""
    _put(product, "a", f"{ARTIFACT_ROOT}/plans/p/_prose.md", "# p, edited after\n")
    product.fr_commit("a", "chore(fr): after the merge", push=True)
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=product.root, check=True)


def _never() -> PushLog:
    raise AssertionError("the push log was read")


@pytest.mark.usefixtures("calendar")
def test_under_quiet_the_baseline_is_the_fr_commit_before_the_merge(quiet: Product) -> None:
    checkout = quiet_feature(quiet)
    landed = _fr_commits(quiet.root)[-1]
    _later(quiet)
    commits = _fr_commits(quiet.root)
    merged = _stamp(len(commits) - 2).replace(":00Z", ":30Z")

    got = find_baseline(
        checkout, checkout.view(), _pr(merged), kept=None, log=lambda: PushLog(_log_of(commits))
    )

    assert isinstance(got, Baseline), got
    assert got.commit == landed
    assert got.record.run == "r1" and got.feature == converted_id_of("a")
    assert got.record.placement == "quiet" and got.record.merged_at == merged


def test_a_later_commit_with_an_earlier_committer_date_changes_nothing(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = quiet_feature(quiet)
    landed = _fr_commits(quiet.root)[-1]
    monkeypatch.setenv("GIT_COMMITTER_DATE", "1000000000 +0000")  # 2001, long before
    _put(quiet, "a", f"{ARTIFACT_ROOT}/plans/p/_prose.md", "# p, back-dated\n")
    git(quiet.wt, "add", "-A")
    git(quiet.wt, "commit", "-qm", "chore(fr): back-dated")
    git(quiet.wt, "push", "-q", "origin", "HEAD:fr")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)
    commits = _fr_commits(quiet.root)

    got = find_baseline(
        checkout, checkout.view(), _pr(_stamp(len(commits) - 2).replace(":00Z", ":30Z")),
        kept=None, log=lambda: PushLog(_log_of(commits)),
    )  # fmt: skip

    assert isinstance(got, Baseline) and got.commit == landed


def _cut(moves: list[HeadChange]) -> Iterator[HeadChange]:
    yield from moves
    raise PushLogCutError("the log runs past 30 pages")


def test_each_reason_is_unknown_and_only_a_final_one_is_kept(quiet: Product) -> None:
    checkout = quiet_feature(quiet)
    commits = _fr_commits(quiet.root)
    view = checkout.view()
    log = _log_of(commits)
    merged = _stamp(len(commits) - 1).replace(":00Z", ":30Z")
    earlier = _stamp(len(commits) - 2).replace(":00Z", ":30Z")
    tip = commits[-1]
    odd = [
        HeadChange(_stamp(59), "e" * 40, tip, True),
        HeadChange(_stamp(58), tip, "e" * 40, False),
    ]
    odd += log

    def ask(moves: object, when: str | None = merged) -> Unknown:
        got = find_baseline(checkout, view, _pr(when), kept=None, log=lambda: moves)  # type: ignore[arg-type,return-value]
        assert isinstance(got, Unknown), got
        return got

    def gh_fails() -> Iterator[HeadChange]:
        raise GhError("HTTP 502")

    def no_log() -> Iterator[HeadChange]:
        raise UnsupportedForgeOperation("branch_moves", "glab")

    final = [
        ask(PushLog(_cut(log[:1])), _stamp(0).replace(":00Z", ":30Z")),  # the log is cut
        ask(PushLog(log), "2026-12-20T09:00:00Z"),  # the branch did not exist yet
        ask(PushLog(log), _stamp(1)),  # a push at the very time of the merge
    ]
    passing = [
        ask(PushLog(log), None),  # no merge time
        ask(PushLog(log), "yesterday"),  # a merge time that cannot be read
        ask(push_log(gh_fails)),  # the forge failed
        ask(push_log(no_log)),  # the forge keeps no such log
        ask(PushLog(log[1:])),  # the log does not hold the fetched tip yet
        ask(PushLog([log[0], log[1]._replace(after="f" * 40), *log[2:]]), earlier),  # a gap
        ask(PushLog(odd), _stamp(58).replace(":00Z", ":30Z")),  # a commit that is not here
    ]
    for got in final:
        assert got.record is not None and got.record.reason == got.why
        assert got.record.commit is None and got.record.head == HEAD
    assert all(got.record is None for got in passing)
    whys = [got.why for got in (*final, *passing)]
    assert len(set(whys)) == len(whys), whys


def test_a_missing_merge_time_reads_no_log_and_is_never_the_first_seen_time(
    quiet: Product,
) -> None:
    checkout = quiet_feature(quiet)

    got = find_baseline(checkout, checkout.view(), _pr(None), kept=None, log=_never)

    assert got == Unknown("the merge time is not known")


def _kept(commit: str | None, **over: object) -> BaselineRecord:
    doc = {"repo": "t/t", "pr": 9, "head": HEAD, "merge_commit": MERGE,
           "merged_at": _stamp(5), "placement": "quiet", "commit": commit,
           "feature": converted_id_of("a"), "run": "r1", **over}  # fmt: skip
    return BaselineRecord.model_validate(doc)


@pytest.mark.usefixtures("calendar")
def test_a_kept_record_is_used_with_no_forge_read(quiet: Product) -> None:
    checkout = quiet_feature(quiet)
    landed = _fr_commits(quiet.root)[-1]
    _later(quiet)
    kept = _kept(landed)

    got = find_baseline(checkout, checkout.view(), _pr(_stamp(5)), kept=kept, log=_never)

    assert got == Baseline(kept, BRANCH)
    # the same instant in another offset is the same merge time
    again = find_baseline(
        checkout, checkout.view(), _pr("2026-12-20T11:05:00+01:00"), kept=kept, log=_never
    )
    assert again == Baseline(kept, BRANCH)
    told = _kept(None, feature=None, run=None, reason="the branch did not exist")
    got = find_baseline(checkout, checkout.view(), _pr(_stamp(5)), kept=told, log=_never)
    assert got == Unknown("the branch did not exist")


@pytest.mark.parametrize(
    ("pr", "over", "word"),
    [
        (_pr(_stamp(5), head="g" * 40), {}, "merged head"),
        (_pr(_stamp(6)), {}, "merge time"),
        (_pr(_stamp(5), merge="n" * 40), {}, "merge commit"),
        (_pr(_stamp(5)), {"run": "r2"}, "run r2"),
        (_pr(_stamp(5)), {"placement": "stealth"}, "placement"),
        (_pr(_stamp(5)), {"feature": "2026-12-other"}, "feature 2026-12-other"),
    ],
)
def test_a_kept_record_that_does_not_hold_is_unknown_and_kept_as_it_is(
    quiet: Product, pr: LandedPr, over: dict[str, object], word: str
) -> None:
    checkout = quiet_feature(quiet)
    kept = _kept(_fr_commits(quiet.root)[-1], **over)

    got = find_baseline(checkout, checkout.view(), pr, kept=kept, log=_never)

    assert isinstance(got, Unknown) and got.record is None and word in got.why, got


def test_a_kept_commit_that_is_no_ancestor_of_the_fetched_tip_is_unknown(
    quiet: Product,
) -> None:
    checkout = quiet_feature(quiet)
    seed = git(quiet.root, "rev-parse", "main").strip()  # a commit, but not of `fr`

    got = find_baseline(checkout, checkout.view(), _pr(_stamp(5)), kept=_kept(seed), log=_never)

    assert isinstance(got, Unknown) and got.record is None and "not on" in got.why, got


# --- stealth: the log asked is the tracking repository's, for the tracking branch --------


def test_under_stealth_the_log_is_the_tracking_repositorys_branch(stealthy: Product) -> None:
    from fr.placement import stealth

    view = Checkout(stealthy.root).view()

    remote, branch = log_source(view)

    assert branch == "main" and remote == stealth.origin_url(view.repo) is not None


def test_under_quiet_the_log_is_the_products_own_fr_branch(quiet: Product) -> None:
    assert log_source(quiet_feature(quiet).view()) == (None, "fr")


@pytest.mark.parametrize(
    ("remote", "url"),
    [
        ("https://github.com/o/r.git", "https://github.com/o/r"),
        ("git@github.example.com:o/r.git", "https://github.example.com/o/r"),
        ("ssh://git@github.com/o/r", "https://github.com/o/r"),
        ("/tmp/tracking", None),
    ],
)
def test_a_tracking_remote_is_read_through_its_own_host(remote: str, url: str | None) -> None:
    assert forge_url(remote) == url


# --- repo: the merge commit on the default branch (R10) -------------------------------------


def _repo_product(tmp_path: Path, *, matrix: bool = False, cursor: bool = True) -> Path:
    """A `repo` placement clone with `feat/a` holding a code change and, unless not
    *cursor*, the run cursor naming it."""
    repo = make_repo(tmp_path)
    git(repo, "checkout", "-q", "-b", BRANCH)
    (repo / "a.txt").write_text("a\n")
    if cursor:
        state = RunState(run="r1", workflow="fr-goal@1", branch=BRANCH,
                         started="2026-10-01T00:00:00Z", cursor="deliver", steps={})  # fmt: skip
        run = repo / KIND_DIRS["run"] / "r1.yaml"
        run.parent.mkdir(parents=True, exist_ok=True)
        run.write_text(dump_run_state(state))
    if matrix:
        (repo / "docs/acceptance").mkdir(parents=True)
        (repo / "docs/acceptance/matrix.yaml").write_text(yaml.safe_dump({"rows": []}))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat(a): code")
    git(repo, "checkout", "-q", "main")
    return repo


def _land(repo: Path, how: str) -> str:
    if how == "squash":
        git(repo, "merge", "-q", "--squash", BRANCH)
        git(repo, "commit", "-qm", "feat(a): squashed (#9)")
    elif how == "rebase":
        git(repo, "merge", "-q", "--ff-only", BRANCH)
    else:
        git(repo, "merge", "-q", "--no-ff", "-m", "Merge feat/a", BRANCH)
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    return git(repo, "rev-parse", "main").strip()


@pytest.mark.parametrize("how", ["squash", "rebase", "merge"])
def test_under_repo_the_baseline_is_the_merge_commit(tmp_path: Path, how: str) -> None:
    repo = _repo_product(tmp_path)
    merge = _land(repo, how)
    checkout = Checkout(repo)

    got = find_baseline(
        checkout, checkout.view(), _pr(_stamp(5), merge=merge), kept=None, log=_never
    )

    assert isinstance(got, Baseline), got
    assert got.commit == merge and got.feature is None and got.record.run == "r1"
    assert got.record.placement == "repo"


def test_under_repo_a_merge_commit_off_the_default_branch_is_unknown(tmp_path: Path) -> None:
    repo = _repo_product(tmp_path)
    off = git(repo, "rev-parse", BRANCH).strip()  # in the clone, never pushed to main
    checkout = Checkout(repo)

    got = find_baseline(checkout, checkout.view(), _pr(_stamp(5), merge=off), kept=None, log=_never)

    assert isinstance(got, Unknown) and got.record is None and "default branch" in got.why


@pytest.mark.parametrize(
    ("matrix", "cursor", "word"),
    [(False, False, "run cursor"), (True, True, "docs/acceptance/matrix.yaml")],
)
def test_under_repo_a_merge_commit_with_no_run_or_the_old_matrix_is_unknown_for_good(
    tmp_path: Path, matrix: bool, cursor: bool, word: str
) -> None:
    repo = _repo_product(tmp_path, matrix=matrix, cursor=cursor)
    merge = _land(repo, "merge")
    checkout = Checkout(repo)

    got = find_baseline(
        checkout, checkout.view(), _pr(_stamp(5), merge=merge), kept=None, log=_never
    )

    assert isinstance(got, Unknown) and word in got.why, got
    assert got.record is not None and got.record.reason == got.why


# --- review p1-r2, p1-r3, p1-r5 ----------------------------------------------------------


def _quiet_found(quiet: Product) -> tuple[Checkout, object]:
    checkout = quiet_feature(quiet)
    commits = _fr_commits(quiet.root)
    merged = _stamp(len(commits) - 1).replace(":00Z", ":30Z")
    return checkout, lambda pr_at=merged, **kw: find_baseline(
        checkout, checkout.view(), _pr(pr_at, **kw), kept=None,
        log=lambda: PushLog(_log_of(_fr_commits(quiet.root))),
    )  # fmt: skip


def test_a_failed_read_at_the_landing_commit_may_pass_and_is_not_kept(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.view import ViewUnreachable
    from fr.placement.view import PlacementView

    _, find = _quiet_found(quiet)

    def fails(*a: object, **k: object) -> str:
        raise ViewUnreachable("Too many open files")

    monkeypatch.setattr(PlacementView, "feature_of", fails)
    got = find()  # type: ignore[operator]

    assert isinstance(got, Unknown) and got.record is None and "open files" in got.why


@pytest.mark.parametrize("empty", ["head", "merge"])
def test_an_empty_merged_head_or_merge_commit_may_pass(quiet: Product, empty: str) -> None:
    _, find = _quiet_found(quiet)

    got = find(**{empty: ""})  # type: ignore[operator]

    assert isinstance(got, Unknown) and got.record is None and "merge commit" in got.why


def _second_run(product: Product, pr: str | None, first: str | None = None) -> None:
    for run, recorded in (("r1", first), ("r2", pr)):
        state = RunState(run=run, workflow="fr-goal@1", branch=BRANCH,
                         started="2026-10-01T00:00:00Z", cursor="deliver", steps={},
                         pr=recorded)  # fmt: skip
        _put(product, "a", f"{KIND_DIRS['run']}/{run}.yaml", dump_run_state(state))
    product.fr_commit("a", "chore(fr): a second run", push=True)
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=product.root, check=True)


OURS = "https://github.com/t/t/pull/9"
THEIRS = "https://github.com/t/t/pull/8"


@pytest.mark.parametrize(
    ("first", "second", "run"),
    [(None, OURS, "r2"), (THEIRS, OURS, "r2"), (None, None, None), (THEIRS, None, None)],
    ids=["one-records-it", "the-other-records-another", "none-records-it", "only-another"],
)
def test_the_run_of_a_branch_with_two_is_the_one_that_records_the_pr(
    quiet: Product, first: str | None, second: str | None, run: str | None
) -> None:
    checkout = quiet_feature(quiet)
    _second_run(quiet, second, first)
    commits = _fr_commits(quiet.root)
    merged = _stamp(len(commits) - 1).replace(":00Z", ":30Z")

    got = find_baseline(
        checkout, checkout.view(), _pr(merged), kept=None, log=lambda: PushLog(_log_of(commits))
    )

    if run is None:
        assert isinstance(got, Unknown) and got.runs == ("r1", "r2"), got
        assert got.record is not None  # read from a commit: final
    else:
        assert isinstance(got, Baseline) and got.record.run == run, got


def test_the_only_run_on_the_branch_is_the_prs_unless_it_records_another(
    quiet: Product,
) -> None:
    from fr.triage.baseline import landed_run

    one = {"run": "r1", "branch": BRANCH}
    assert landed_run([one], BRANCH, "t/t", 9) == "r1"
    assert landed_run([{**one, "pr": OURS}], BRANCH, "t/t", 9) == "r1"
    assert landed_run([{**one, "pr": THEIRS}], BRANCH, "t/t", 9).final  # type: ignore[union-attr]
    assert landed_run([], BRANCH, "t/t", 9).final  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("recorded", "run"),
    [(f"{OURS}/", "r1"), (OURS.upper().replace("HTTPS", "https"), "r1"),
     ("https://github.com/acme/fork/pull/9", None), (9, None)],
    ids=["trailing-slash", "any-case", "same-number-another-repo", "not-a-url"],
)  # fmt: skip
def test_only_this_repositorys_url_of_the_pr_names_it(recorded: object, run: str | None) -> None:
    """Moved from the old loose read (`_run_text` with *pr*), which the landing replaced."""
    from fr.triage.baseline import Cannot, landed_run

    got = landed_run([{"run": "r1", "branch": BRANCH, "pr": recorded}], BRANCH, "t/t", 9)

    if run is None:
        assert isinstance(got, Cannot) and got.final, got
    else:
        assert got == run


def test_a_runs_live_and_archived_cursors_are_one_run() -> None:
    from fr.triage.baseline import landed_run

    one = {"run": "r1", "branch": BRANCH}
    assert landed_run([one, dict(one)], BRANCH, "t/t", 9) == "r1"
    assert landed_run([{**one, "pr": OURS}, one], BRANCH, "t/t", 9) == "r1"


def test_a_pr_a_step_emitted_is_the_runs_too() -> None:
    """Review p1-r19: the deliver step records the PR in `steps.<step>.emitted.pr`."""
    from fr.triage.baseline import Cannot, landed_run

    def run(rid: str, pr: str) -> dict[str, object]:
        return {"run": rid, "branch": BRANCH, "steps": {"deliver": {"emitted": {"pr": pr}}}}

    assert landed_run([run("r1", THEIRS), run("r2", OURS)], BRANCH, "t/t", 9) == "r2"
    other = landed_run([run("r1", THEIRS)], BRANCH, "t/t", 9)
    assert isinstance(other, Cannot) and other.final


# --- review p1-r25: a kept reason answers as the first pass did --------------------------------


def _final_case(
    name: str, quiet: Product, tmp_path: Path
) -> tuple[Checkout, LandedPr, Callable[[], PushLog]]:
    """`(clone, PR, its push log)` of a landing that is unknown for a final reason *name*."""
    if name in ("repo-no-run", "repo-matrix"):
        here = tmp_path / "repo-case"
        here.mkdir()
        repo = _repo_product(here, matrix=name == "repo-matrix", cursor=name == "repo-matrix")
        merge = _land(repo, "merge")
        return Checkout(repo), _pr(_stamp(5), merge=merge), _never
    checkout = quiet_feature(quiet, run=name != "no-cursor")
    if name in ("two-runs", "only-another"):
        _second_run(quiet, None, THEIRS if name == "only-another" else None)
        if name == "only-another":  # r1 records another PR and r2 is dropped: one run
            (quiet.feature_root("a") / KIND_DIRS["run"] / "r2.yaml").unlink()
            quiet.fr_commit("a", "chore(fr): one run", push=True)
            subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)
    commits = _fr_commits(quiet.root)
    log = _log_of(commits)
    after = _stamp(len(commits) - 1).replace(":00Z", ":30Z")
    when, moves, branch = after, log, BRANCH
    if name == "cut":
        when = _stamp(0).replace(":00Z", ":30Z")
    elif name == "not-yet":
        when = "2026-12-20T09:00:00Z"
    elif name == "same-time":
        when = _stamp(len(commits) - 1)
    elif name == "deleted":
        moves = [HeadChange(_stamp(59), commits[-1], ZERO, False), *log]
        when = _stamp(59).replace(":00Z", ":30Z")
    elif name == "no-feature":
        branch = "feat/nobody"

    def push_log() -> PushLog:
        return PushLog(_cut(log[:1]) if name == "cut" else moves)

    return checkout, LandedPr("t/t", 9, branch, HEAD, MERGE, when), push_log


FINAL = ["cut", "not-yet", "same-time", "deleted", "no-feature", "no-cursor", "two-runs",
         "only-another", "repo-no-run", "repo-matrix"]  # fmt: skip


@pytest.mark.parametrize("name", FINAL)
def test_a_kept_final_reason_answers_exactly_as_the_first_pass(
    name: str, quiet: Product, tmp_path: Path
) -> None:
    from dataclasses import replace

    checkout, pr, log = _final_case(name, quiet, tmp_path)
    view = checkout.view()

    first = find_baseline(checkout, view, pr, kept=None, log=log)
    assert isinstance(first, Unknown) and first.record is not None, (name, first)
    again = find_baseline(checkout, view, pr, kept=first.record, log=_never)

    assert again == replace(first, record=None), name
