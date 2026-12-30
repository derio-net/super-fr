"""Green PR evidence that survives a main advance under an enforced queue (spec
2026-12-batch-queue-delivery-evidence R1-R6, R9; plan P1.T3).

Every world is real git: a bare `origin` at `../derio-net/super-fr.git` (it answers
`ls-remote` and serves any commit by sha, as GitHub does), a batch branch with an open PR,
the PR's merge commit at `refs/pull/7/merge`, and a `FakeGhClient` serving the captured check
records (`tests/fixtures/github_rest/commit_checks/`) and the captured rules and rulesets of
this repo (`tests/fixtures/github_rest/queue_enforcement/`). A gate's run time, its notice
and a weakened fact are derived from those captures, and each test says which.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fr.config.protection import ProtectionError, ProtectionReadError, UncheckedTipError
from fr.gh import GhError
from fr.git import GitUnavailableError
from fr.run import ci_evidence as ci
from fr.run.evidence.ci import ci_tests_witness
from fr.run.witness import parse_witness
from fr.settings import SettingsError

from tests.unit.fakes import FakeGhClient
from tests.unit.test_queue_enforcement import CAPTURED, PROTECT, REQUIRE, RULES, RULESETS
from tests.unit.test_run_ci_evidence import REPO, _with

BATCH = "feat/batch-2026-12-x"
TRIAGE = "queue:\n  ci: push\n"
CHECK_RUN = 113374481054  # the captured green head's ci-ok check run
NOTICE = {
    "path": ".github",
    "start_line": 8,
    "end_line": 8,
    "annotation_level": "notice",
    "title": "fr-tested-merge",
    "raw_details": "",
}  # the captured ci-lane annotation's shape (`annotations-162815645434.json`), retitled


def _git(repo: Path, *args: str, date: str | None = None) -> str:
    env = dict(os.environ)
    if date is not None:
        env.update(GIT_COMMITTER_DATE=date, GIT_AUTHOR_DATE=date)
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


@dataclass
class World:
    root: Path
    origin: Path
    client: FakeGhClient
    head: str
    base: str  # main when the PR's CI ran

    def advance(self, n: int = 1) -> str:
        """Land *n* commits on origin's main, as other PRs would; this clone is not fetched."""
        tip = _git(self.origin, "rev-parse", "main")
        for i in range(n):
            tip = _git(self.origin, "commit-tree", f"{tip}^{{tree}}", "-p", tip, "-m", f"land {i}",
                       date=f"2026-12-0{2 + i}T00:00:00Z")  # fmt: skip
        _git(self.origin, "update-ref", "refs/heads/main", tip)
        return tip

    def merge(self, base: str, date: str = "2026-12-01T10:00:00Z") -> str:
        """GitHub's merge commit of the PR head onto *base*, written at *date* on the forge:
        this clone does not hold it."""
        return _git(self.origin, "commit-tree", f"{self.head}^{{tree}}", "-p", base, "-p",
                    self.head, "-m", "merge", date=date)  # fmt: skip

    def merge_ref(self, merge: str) -> None:
        _git(self.origin, "update-ref", "refs/pull/7/merge", merge)

    def gate(self, name: str = "ci-ok", **fields: Any) -> dict[str, Any]:
        """The PR head's gate: the captured green record, run for PR 7 against main."""
        record = next(c for c in self.client.commit_checks_by_sha[REPO, self.head]
                      if c["name"] == name)  # fmt: skip
        record.update(fields)
        return record

    def notice(self, *messages: str, check_run: int = CHECK_RUN) -> None:
        """What `ci-ok` prints (`scripts/ci_lane.py record`): its captured ci-lane notice, then
        an `fr-tested-merge` one per message."""
        lane = json.loads((CAPTURED / "annotations-162815645434.json").read_text())
        self.client.annotations[REPO, check_run] = [
            *lane, *(dict(NOTICE, message=m) for m in messages)
        ]  # fmt: skip


def world(tmp_path: Path, *, branch: str = BATCH, triage: str | None = TRIAGE) -> World:
    origin = tmp_path / "derio-net" / "super-fr.git"
    origin.parent.mkdir()
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    _git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    _git(origin, "config", "user.email", "t@example.com")  # the merges are written here
    _git(origin, "config", "user.name", "T")
    root = tmp_path / "work"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "T")
    _git(root, "remote", "add", "origin", "../derio-net/super-fr.git")
    (root / "src").mkdir()
    (root / "src" / "x.py").write_text("x = 1\n")
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / ".github" / "workflows" / "ci.yml").write_text("on: pull_request\n")
    (root / ".fr").mkdir()
    (root / ".fr" / "ci.yaml").write_text("gate_checks: [ci-ok]\n")
    if triage is not None:
        (root / ".fr" / "triage.yaml").write_text(triage)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "seed", date="2026-12-01T00:00:00Z")
    _git(root, "push", "-q", "origin", "main")
    _git(root, "checkout", "-qb", branch)
    (root / "src" / "y.py").write_text("y = 2\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "feat: y", date="2026-12-01T01:00:00Z")
    _git(root, "push", "-q", "origin", branch)
    _git(root, "fetch", "-q", "origin")
    _git(root, "remote", "set-head", "origin", "main")
    head, base = _git(root, "rev-parse", "HEAD"), _git(root, "rev-parse", "origin/main")
    client = FakeGhClient()
    client.add_pr(REPO, 7, head_ref=branch, head_oid=head)
    client.branch_rule_replies = {(REPO, "main"): copy.deepcopy(RULES)}  # type: ignore[attr-defined]
    for i, reply in copy.deepcopy(RULESETS).items():
        client.rulesets[REPO, i] = reply
    w = World(root, origin, client, head, base)
    merge = w.merge(base)
    w.merge_ref(merge)
    # DERIVED: the captured green head's records, its ci-ok run made for PR 7 against main
    # after the merge commit was written
    client.commit_checks_by_sha[REPO, head] = _with(
        "green-head", "ci-ok", base_sha=base, run_prs=[7], run_pr_bases={7: "main"},
        run_created_at="2026-12-01T10:00:05Z", check_run_id=CHECK_RUN,
    )  # fmt: skip
    return w


def _queue_witness(w: World, merge: str, base: str | None = None) -> str:
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    parsed = parse_witness(witness)
    assert parsed is not None and parsed.queue, witness
    assert (parsed.tested, parsed.base, parsed.merge) == (w.head, base or w.base, merge)
    return witness


def _rule_reads(w: World) -> list[str]:
    return [n for n, _ in w.client.calls if n in ("branch_rules", "ruleset")]


# ── the tested base stays proof (P1.T3.S2) ─────────────────────────────────


def test_an_unmoved_main_gives_a_queue_witness_naming_the_tested_merge(tmp_path: Path) -> None:
    w = world(tmp_path)
    merge = _git(w.origin, "rev-parse", "refs/pull/7/merge")
    witness = _queue_witness(w, merge)
    assert witness.startswith(f"ci:{w.head}+{w.base};landing=queue;proof={merge}.")


@pytest.mark.parametrize("advances", [1, 3])
def test_a_green_run_stays_proof_after_main_advances(tmp_path: Path, advances: int) -> None:
    w = world(tmp_path)
    merge = _git(w.origin, "rev-parse", "refs/pull/7/merge")
    tip = w.advance(advances)
    witness = _queue_witness(w, merge)
    assert tip not in witness  # the base CI tested, never the tip


def test_githubs_stale_reported_base_is_no_refusal(tmp_path: Path) -> None:
    w = world(tmp_path)
    merge = _git(w.origin, "rev-parse", "refs/pull/7/merge")
    w.advance()
    w.gate(base_sha=_git(w.origin, "rev-parse", "main"))  # GitHub reports the PR's base now
    _queue_witness(w, merge)


def test_a_rebuilt_merge_ref_with_the_notice_present_proves_the_tested_merge(
    tmp_path: Path,
) -> None:
    w = world(tmp_path)
    tested = _git(w.origin, "rev-parse", "refs/pull/7/merge")
    tip = w.advance()
    w.merge_ref(w.merge(tip, date="2026-12-03T00:00:00Z"))  # GitHub rebuilt it on the new tip
    w.notice(tested)
    _queue_witness(w, tested)


def test_only_a_notice_of_that_title_names_the_tested_merge(tmp_path: Path) -> None:
    w = world(tmp_path)
    merge = _git(w.origin, "rev-parse", "refs/pull/7/merge")
    w.notice(merge)
    # DERIVED: the same title at another level is somebody else's line
    w.client.annotations[REPO, CHECK_RUN].append(
        dict(NOTICE, annotation_level="warning", message="not a sha")
    )
    _queue_witness(w, merge)


def test_no_notice_while_the_live_merge_ref_predates_the_run(tmp_path: Path) -> None:
    w = world(tmp_path)
    merge = _git(w.origin, "rev-parse", "refs/pull/7/merge")
    w.advance()  # GitHub has not rebuilt the merge ref yet
    _queue_witness(w, merge)


# ── refusals under the queue rule (P1.T3.S3) ───────────────────────────────


def _refused(w: World, match: str) -> str:
    with pytest.raises(ci.CiEvidenceRefused, match=match) as exc:
        ci.verify_ci(w.root, w.client, expected_base="main")
    text = str(exc.value)
    assert "did not succeed" not in text and "failure" not in text  # never a failed test
    return text


def test_a_run_older_than_the_merge_ref_with_no_notice_is_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    tip = w.advance()
    w.merge_ref(w.merge(tip, date="2026-12-03T00:00:00Z"))
    assert "fr-tested-merge" in _refused(w, "created before")


UNBOUND = [
    ({"run_event": "push"}, "a push run, not a pull_request run"),
    ({"run_prs": [8]}, "not for PR #7 alone"),
    ({"run_prs": [7, 8]}, "not for PR #7 alone"),
    ({"run_prs": []}, "not for PR #7 alone"),
    ({"run_pr_bases": {7: "other"}}, "not against main"),
    ({"run_created_at": "2026-12-01T09:59:59Z"}, "created before"),
    ({"run_created_at": ""}, "created before"),
    ({"run_id": 0}, "no Actions run"),
    ({"run_attempt": 0}, "no Actions run"),
]


@pytest.mark.parametrize("notice", [True, False], ids=["notice", "merge-ref"])
@pytest.mark.parametrize(("fields", "why"), UNBOUND)
def test_a_gate_run_not_made_for_this_prs_merge_is_refused_naming_why(
    tmp_path: Path, notice: bool, fields: dict[str, Any], why: str
) -> None:
    w = world(tmp_path)
    if notice:
        w.notice(_git(w.origin, "rev-parse", "refs/pull/7/merge"))
    w.gate(**fields)
    text = _refused(w, why)
    assert "start a new pull-request run" in text and "re-run CI" not in text


def test_a_commit_status_gate_is_named_as_one(tmp_path: Path) -> None:
    w = world(tmp_path)
    # DERIVED: what `commit_checks` answers for a status, but with a run to reach this check
    w.gate(check_run_id=0, workflow="", run_id=0)
    _refused(w, "no Actions run")


def test_a_pr_with_no_merge_ref_and_no_notice_is_refused_naming_it(tmp_path: Path) -> None:
    w = world(tmp_path)
    _git(w.origin, "update-ref", "-d", "refs/pull/7/merge")
    _refused(w, "no merge ref")


def test_a_repeated_notice_is_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    merge = _git(w.origin, "rev-parse", "refs/pull/7/merge")
    w.notice(merge, merge)
    _refused(w, "2 fr-tested-merge notices")


@pytest.mark.parametrize("message", ["not a sha", "C" * 40, "c" * 39, ""])
def test_a_malformed_notice_is_refused_not_skipped(tmp_path: Path, message: str) -> None:
    w = world(tmp_path)
    w.notice(message)
    _refused(w, "malformed")


def test_a_notice_naming_an_unfetchable_commit_is_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.notice("0123456789abcdef0123456789abcdef01234567")
    _refused(w, "cannot be fetched")


def test_a_notice_naming_a_commit_with_other_parents_is_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.notice(w.head)  # the head itself: one parent, not a merge of the head
    _refused(w, "parents")


def test_a_notice_naming_a_base_outside_the_targets_history_is_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    side = _git(w.origin, "commit-tree", f"{w.base}^{{tree}}", "-p", w.base, "-m", "side")
    w.notice(w.merge(side, date="2026-12-01T09:00:00Z"))
    _refused(w, "history")


def test_two_gates_naming_different_merges_are_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.root.joinpath(".fr/ci.yaml").write_text("gate_checks: [ci-ok, lint]\n")
    _git(w.root, "commit", "-qam", "chore: gates")
    w.head = _git(w.root, "rev-parse", "HEAD")
    _git(w.root, "push", "-q", "origin", BATCH)
    w.client.prs[REPO, 7]["head_oid"] = w.head
    for rule in w.client.branch_rule_replies[REPO, "main"]:  # type: ignore[attr-defined]
        if rule["type"] == "required_status_checks":  # DERIVED: lint required beside ci-ok
            rule["parameters"]["required_status_checks"].append({"context": "lint"})
    first = w.merge(w.base, date="2026-12-01T09:00:00Z")
    second = w.merge(w.base, date="2026-12-01T09:30:00Z")
    w.merge_ref(second)
    w.client.commit_checks_by_sha[REPO, w.head] = _with(
        "green-head", "ci-ok", base_sha=w.base, run_prs=[7], run_pr_bases={7: "main"},
        run_created_at="2026-12-01T10:00:05Z", check_run_id=CHECK_RUN,
    )  # fmt: skip
    for record in w.client.commit_checks_by_sha[REPO, w.head]:
        if record["name"] == "lint":
            record.update(run_prs=[7], run_pr_bases={7: "main"}, check_run_id=CHECK_RUN + 1,
                          run_created_at="2026-12-01T10:00:05Z")  # fmt: skip
    w.notice(first)
    w.notice(second, check_run=CHECK_RUN + 1)
    _refused(w, "different merge")


def test_a_rewound_target_is_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    other = _git(w.origin, "commit-tree", f"{w.base}^{{tree}}", "-m", "rewritten root")
    _git(w.origin, "update-ref", "refs/heads/main", other)
    _refused(w, "history")


def test_a_retargeted_pr_is_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.client.prs[REPO, 7]["base_ref"] = "release"
    _refused(w, "base")


def test_a_changed_head_is_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.client.prs[REPO, 7]["head_oid"] = "e" * 40
    _refused(w, "head")


def test_a_conflicting_pr_is_refused(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.client.prs[REPO, 7]["mergeable"] = "CONFLICTING"
    _refused(w, "conflicts")


@pytest.mark.parametrize(
    ("fields", "match"),
    [
        ({"run_conclusion": "cancelled"}, "superseded|cancelled"),
        ({"conclusion": "cancelled", "run_conclusion": "cancelled"}, "cancelled"),
    ],
    ids=["superseded", "cancelled"],
)
def test_a_superseded_or_cancelled_gate_is_refused(
    tmp_path: Path, fields: dict[str, Any], match: str
) -> None:
    w = world(tmp_path)
    w.advance()
    w.gate(**fields)
    with pytest.raises(ci.CiEvidenceRefused, match=match):
        ci.verify_ci(w.root, w.client, expected_base="main")


def test_a_failed_gate_is_refused_as_failed(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.advance()
    w.gate(conclusion="failure", run_conclusion="failure")
    with pytest.raises(ci.CiEvidenceRefused, match="did not succeed"):
        ci.verify_ci(w.root, w.client, expected_base="main")


def test_a_pending_gate_stays_pending(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.advance()
    w.gate(run_status="in_progress", run_conclusion="")
    with pytest.raises(ci.CiPending):
        ci.verify_ci(w.root, w.client, expected_base="main")


# ── the current-base rule keeps working (P1.T3.S4) ─────────────────────────


def test_an_unmanaged_branch_still_refuses_a_moved_base_and_reads_no_rules(tmp_path: Path) -> None:
    w = world(tmp_path, branch="feat/other")
    w.advance()
    with pytest.raises(ci.CiEvidenceRefused, match="changed") as exc:
        ci.verify_ci(w.root, w.client, expected_base="main")
    assert "queue" not in str(exc.value)
    assert _rule_reads(w) == [] and not [n for n, _ in w.client.calls if n == "check_annotations"]


@pytest.mark.parametrize(
    "branch",
    [
        "chore/closeout-2026-12-30-1",
        "chore/closeout-feat-batch-x",
        "chore/triage-state-s-wave-2",
        "chore/ops-p",
        "chore/archive-p",
    ],  # fmt: skip
)
def test_the_drivers_own_branches_count_as_unmanaged(tmp_path: Path, branch: str) -> None:
    w = world(tmp_path, branch=branch)
    w.advance()
    with pytest.raises(ci.CiEvidenceRefused, match="changed"):
        ci.verify_ci(w.root, w.client, expected_base="main")
    assert _rule_reads(w) == []


def test_an_unmanaged_branch_on_an_unmoved_base_proves_as_today(tmp_path: Path) -> None:
    w = world(tmp_path, branch="feat/other")
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    parsed = parse_witness(witness)
    assert parsed is not None and not parsed.queue and parsed.base == w.base


@pytest.mark.parametrize(
    ("triage", "fact"),
    [
        (None, "no .fr/triage.yaml"),
        ("{}\n", "no `queue:` block"),
        ("queue:\n  ci: push\n  land: merge\n", "queue.land: merge"),
        ("queue: [not, a, block]\n", "cannot be read"),
    ],
    ids=["no-file", "no-block", "land-merge", "malformed"],
)
def test_an_unenforced_configuration_refuses_a_moved_base_naming_the_fact(
    tmp_path: Path, triage: str | None, fact: str
) -> None:
    w = world(tmp_path, triage=triage)
    w.advance()
    with pytest.raises(ci.CiEvidenceRefused, match="changed") as exc:
        ci.verify_ci(w.root, w.client, expected_base="main")
    assert fact in str(exc.value)
    assert _rule_reads(w) == []


def test_a_hidden_bypass_list_refuses_a_moved_base_naming_the_fact(tmp_path: Path) -> None:
    w = world(tmp_path)
    del w.client.rulesets[REPO, REQUIRE]["bypass_actors"]
    w.advance()
    with pytest.raises(ci.CiEvidenceRefused, match="changed") as exc:
        ci.verify_ci(w.root, w.client, expected_base="main")
    assert "bypass list is hidden" in str(exc.value)
    with pytest.raises(ci.CiEvidenceRefused, match="bypass list is hidden"):
        ci.verify_ci(w.root, w.client, expected_base="main")  # the target is fetched now


def test_an_unenforced_repo_on_an_unmoved_base_proves_under_the_current_base_rule(
    tmp_path: Path,
) -> None:
    w = world(tmp_path)
    w.client.rulesets[REPO, PROTECT]["bypass_actors"] = [{"actor_id": 5}]
    parsed = parse_witness(ci.verify_ci(w.root, w.client, expected_base="main"))
    assert parsed is not None and not parsed.queue


def _verdict(w: World, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr("fr.hostclient.client_for", lambda root: w.client)
    return ci_tests_witness("deliver", w.root, done=True, expected_base="main")


def test_an_enforcement_read_that_fails_for_now_is_pending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world(tmp_path)
    w.advance()
    w.client.branch_rule_replies[REPO, "main"] = GhError("HTTP 502: Bad Gateway")  # type: ignore[attr-defined]
    verdict = _verdict(w, monkeypatch)
    assert verdict.witness is None and verdict.exit_code == ci.CI_PENDING_EXIT
    text = verdict.refusal[0].text
    assert "merge queue" in text and "Nothing was recorded" in text
    assert "CI has not finished" not in text


@pytest.mark.parametrize("read", ["ls-remote --symref", "fetch"])
def test_an_origin_that_cannot_be_reached_for_the_queue_rule_is_pending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, read: str
) -> None:
    w = world(tmp_path)
    answer = ci.git_answer

    def unreachable(root: Path, *args: str) -> Any:
        if " ".join(args).startswith(read):
            return subprocess.CompletedProcess(args, 128, "", "fatal: could not read from remote")
        return answer(root, *args)

    monkeypatch.setattr(ci, "git_answer", unreachable)
    verdict = _verdict(w, monkeypatch)
    assert verdict.witness is None and verdict.exit_code == ci.CI_PENDING_EXIT
    text = verdict.refusal[0].text
    assert "could not read from remote" in text and "Nothing was recorded" in text


@pytest.mark.parametrize("where", ["branch_rules", "ruleset"])
def test_a_rules_reply_that_is_not_json_leaves_the_current_base_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    w = world(tmp_path)
    w.advance()
    monkeypatch.setattr(w.client, where, lambda *a, **k: json.loads("<html>"))
    verdict = _verdict(w, monkeypatch)
    assert verdict.witness is None and verdict.exit_code == 2
    assert "changed" in verdict.refusal[0].text and "malformed" in verdict.refusal[0].text


def test_a_notice_list_that_is_not_json_is_refused_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Never read as "no notice": the live merge ref here would have proven the run."""
    w = world(tmp_path)
    monkeypatch.setattr(w.client, "check_annotations", lambda *a, **k: json.loads("<html>"))
    verdict = _verdict(w, monkeypatch)
    assert verdict.witness is None and verdict.exit_code == 2
    assert "list of notices on ci-ok's check run is malformed" in verdict.refusal[0].text


def timed_out() -> SettingsError:
    """`read_at_default`'s error when git gave no answer: a `SettingsError` whose cause is
    git's."""
    exc = SettingsError("cannot read the settings: git show timed out after 30s")
    exc.__cause__ = GitUnavailableError("git show timed out after 30s")
    return exc


def test_a_git_error_while_reading_the_history_is_not_a_rewritten_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world(tmp_path)
    answer = ci.git_answer

    def broken(root: Path, *args: str) -> Any:
        if args[:2] == ("merge-base", "--is-ancestor"):
            return subprocess.CompletedProcess(args, 128, "", "fatal: bad object")
        return answer(root, *args)

    monkeypatch.setattr(ci, "git_answer", broken)
    assert "rewritten" not in _refused(w, "fatal: bad object")


@pytest.mark.parametrize(
    "error",
    [
        ProtectionReadError("the rules of fr-config could not be read: HTTP 502"),
        UncheckedTipError("cannot fetch fr-config from origin"),
        timed_out(),
    ],  # fmt: skip
    ids=["protection-read", "unchecked-tip", "git-timeout"],
)
def test_a_configuration_read_that_fails_for_now_is_pending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    w = world(tmp_path)
    w.advance()

    def failed(*args: Any, **kwargs: Any) -> str:
        raise error

    monkeypatch.setattr("fr.config.protection.read_checked", failed)
    verdict = _verdict(w, monkeypatch)
    assert verdict.witness is None and verdict.exit_code == ci.CI_PENDING_EXIT
    assert _rule_reads(w) == []


def test_an_unprotected_configuration_branch_leaves_the_current_base_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world(tmp_path)
    w.advance()

    def unprotected(*args: Any, **kwargs: Any) -> str:
        raise ProtectionError("fr will not trust the queue: fr-config on derio-net/super-fr "
                              "is not protected (no ruleset on this branch)")  # fmt: skip

    monkeypatch.setattr("fr.config.protection.read_checked", unprotected)
    verdict = _verdict(w, monkeypatch)
    assert verdict.witness is None and verdict.exit_code == 2
    assert "changed" in verdict.refusal[0].text and "not protected" in verdict.refusal[0].text


def test_the_captured_annotation_shape_is_the_notice_shape() -> None:
    captured = json.loads((CAPTURED / "annotations-162815645434.json").read_text())[0]
    assert set(NOTICE) | {"message", "blob_href", "start_column", "end_column"} == set(captured)
