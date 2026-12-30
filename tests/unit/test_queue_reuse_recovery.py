"""Reuse, local logs, recovery and the PR body under the queue rule (spec
2026-12-batch-queue-delivery-evidence R4, R5, R6, R10; plan P1.T4).

The worlds are `test_queue_ci_evidence`'s: real git, captured check records, rules and
rulesets, each derived field said there.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.gh import GhError
from fr.record.pr_body import _tests
from fr.run import ci_evidence as ci
from fr.run.code_tree import code_tree
from fr.run.evidence.suite import reuse_tests_witness
from fr.run.model import RunState, StepRecord, UnitRecord
from fr.run.witness import parse_witness

from tests.unit.test_queue_ci_evidence import BATCH, CHECK_RUN, World, _git, _rule_reads, world
from tests.unit.test_queue_enforcement import PROTECT
from tests.unit.test_run_ci_evidence import REPO, _with


def _state(w: World, witness: str, *, step: str = "implement", unit: str = "phase/1") -> RunState:
    return RunState(
        run="r", workflow="fr-goal@2", branch=BATCH, started="2026-12-01T00:00:00+00:00",
        cursor="deliver", base_branch="main",
        steps={step: StepRecord(state="done", units={
            unit: UnitRecord(state="done", evidence={"tests": witness})})},
    )  # fmt: skip


def _rebuilt(w: World, advances: int = 1) -> str:
    """Main advanced and GitHub rebuilt the PR's merge ref on it; no notice anywhere."""
    tip = w.advance(advances)
    w.merge_ref(w.merge(tip, date="2026-12-09T00:00:00Z"))
    return tip


def _client_for(monkeypatch: pytest.MonkeyPatch, w: World) -> None:
    monkeypatch.setattr("fr.hostclient.client_for", lambda root: w.client)


def _log(w: World, base: str, *, queue: bool = True) -> str:
    landing = ";landing=queue" if queue else ""
    return f"suite.log@0123456789ab;base={base}{landing};tree={code_tree(w.root)}"


# ── tests: reuse (P1.T4.S1) ────────────────────────────────────────────────


def test_reuse_of_a_phases_ci_witness_survives_main_advancing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    _rebuilt(w)
    _client_for(monkeypatch, w)
    verdict = reuse_tests_witness("deliver", w.root, _state(w, witness))
    assert verdict.witness == witness, verdict.refusal


def test_reuse_of_a_phases_log_witness_survives_main_advancing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world(tmp_path)
    witness = _log(w, w.base)
    w.advance(3)
    _client_for(monkeypatch, w)
    verdict = reuse_tests_witness("deliver", w.root, _state(w, witness))
    assert verdict.witness == f"reused:phase/1:{witness}", verdict.refusal


def test_reuse_of_a_queue_log_witness_is_refused_once_enforcement_lapses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world(tmp_path)
    w.client.rulesets[REPO, PROTECT]["bypass_actors"] = [{"actor_id": 5}]
    w.advance()
    _client_for(monkeypatch, w)
    verdict = reuse_tests_witness("deliver", w.root, _state(w, _log(w, w.base)))
    assert verdict.witness is None
    assert "merge queue" in verdict.refusal[0].text and "bypass" in verdict.refusal[0].text


def test_reuse_of_a_current_base_log_witness_keeps_the_current_base_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world(tmp_path)
    w.advance()
    _git(w.root, "fetch", "-q", "origin")
    _client_for(monkeypatch, w)
    verdict = reuse_tests_witness("deliver", w.root, _state(w, _log(w, w.base, queue=False)))
    assert verdict.witness is None and "base changed" in verdict.refusal[0].text
    assert _rule_reads(w) == []


# ── a local log (R10) ──────────────────────────────────────────────────────


def test_a_local_log_is_bound_to_the_newest_target_commit_its_tree_holds(tmp_path: Path) -> None:
    w = world(tmp_path)
    tip = w.advance(2)
    assert ci.log_base(w.root, w.client, BATCH, "main") == (w.base, True)
    _git(w.root, "fetch", "-q", "origin")
    _git(w.root, "merge", "-q", "--no-edit", "origin/main")
    assert ci.log_base(w.root, w.client, BATCH, "main") == (tip, True)


def test_a_local_log_outside_the_queue_rule_is_bound_to_the_tip(tmp_path: Path) -> None:
    w = world(tmp_path, branch="feat/other")
    tip = w.advance()
    _git(w.root, "fetch", "-q", "origin")
    assert ci.log_base(w.root, w.client, "feat/other", "main") == (tip, False)
    assert _rule_reads(w) == []


@pytest.mark.parametrize("forge", ["gitlab", "gitea"])
def test_a_local_log_on_gitlab_or_gitea_makes_no_forge_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: str
) -> None:
    w = world(tmp_path)
    tip = w.advance()
    _git(w.root, "fetch", "-q", "origin")
    services = SimpleNamespace(forge=SimpleNamespace(type=forge), ci=SimpleNamespace(type="none"))
    monkeypatch.setattr("fr.services.resolve.resolve_services", lambda root: services)
    calls_before = list(w.client.calls)
    assert ci.log_base(w.root, w.client, BATCH, "main") == (tip, False)
    assert w.client.calls == calls_before


def test_a_failed_enforcement_read_leaves_a_local_log_pending(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.client.rulesets[REPO, PROTECT] = GhError("HTTP 502: Bad Gateway")
    with pytest.raises(ci.EnforcementUnread):
        ci.log_base(w.root, w.client, BATCH, "main")


# ── publication recovery (P1.T4.S1) ────────────────────────────────────────


@pytest.mark.parametrize("advances", [1, 3])
def test_recovery_after_main_advances_uses_the_recorded_merge_commit(
    tmp_path: Path, advances: int
) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    _rebuilt(w, advances)
    assert ci.verify_ci(w.root, w.client, expected_base="main", recovery=witness) == witness


def _not_rechecked(w: World, witness: str, match: str = "") -> None:
    try:
        again = ci.verify_ci(w.root, w.client, expected_base="main", recovery=witness)
    except ci.CiEvidenceRefused as e:
        assert match in str(e)
        return
    assert not match and again != witness


def test_recovery_is_refused_once_enforcement_lapses(tmp_path: Path) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    _rebuilt(w)
    w.client.rulesets[REPO, PROTECT]["bypass_actors"] = [{"actor_id": 5}]
    _not_rechecked(w, witness, "relies on the merge queue")


def test_recovery_is_refused_after_a_gate_is_re_run(tmp_path: Path) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    _rebuilt(w)
    w.gate(run_attempt=2)
    _not_rechecked(w, witness)


def test_recovery_is_refused_after_the_gate_set_changes(tmp_path: Path) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    side = tmp_path / "side"  # main declares a new gate; the PR head is unchanged
    _git(tmp_path, "clone", "-q", str(w.origin), str(side))
    side.joinpath(".fr/ci.yaml").write_text("gate_checks: [ci-ok, lint]\n")
    _git(side, "-c", "user.email=t@example.com", "-c", "user.name=T", "commit", "-qam", "gates")
    _git(side, "push", "-q", "origin", "main")
    _git(w.root, "fetch", "-q", "origin")
    for rule in w.client.branch_rule_replies[REPO, "main"]:  # type: ignore[attr-defined]
        if rule["type"] == "required_status_checks":
            rule["parameters"]["required_status_checks"].append({"context": "lint"})
    _not_rechecked(w, witness, "lint")


def test_recovery_is_refused_after_the_pr_is_retargeted(tmp_path: Path) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    w.client.prs[REPO, 7]["base_ref"] = "release"
    _not_rechecked(w, witness, "targets release")


def test_a_current_base_witness_is_rechecked_under_the_current_base_rule(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.client.rulesets[REPO, PROTECT]["bypass_actors"] = [{"actor_id": 5}]
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    assert not parse_witness(witness).queue  # type: ignore[union-attr]
    w.client.rulesets[REPO, PROTECT]["bypass_actors"] = []  # enforced now: no matter
    w.advance()
    w.client.calls.clear()
    _not_rechecked(w, witness, "changed")
    assert _rule_reads(w) == []


def test_delivery_pr_after_an_advance_takes_its_rule_from_the_witness(tmp_path: Path) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    current = witness.replace(";landing=queue", "")
    w.advance()
    w.client.calls.clear()
    with pytest.raises(ci.CiEvidenceRefused, match="changed"):  # a stale fetch, as today
        ci.delivery_pr(w.root, w.client, "main", BATCH, witness=current)
    found = ci.delivery_pr(w.root, w.client, "main", BATCH, witness=witness)
    assert found["url"] == w.client.prs[REPO, 7]["url"]
    assert _rule_reads(w) == []


# ── the lost acknowledgement (P1.T4.S3) ────────────────────────────────────


def _published(w: World) -> str:
    """The receipt commit on the PR, its own CI green on the merge ref GitHub built for it,
    whose notice it printed. *w*'s head is the published one from here on."""
    runs = w.root / ARTIFACT_ROOT / "runs"
    runs.mkdir(parents=True)
    (runs / "r.yaml").write_text("run: r\n")
    _git(w.root, "add", "-A")
    _git(w.root, "commit", "-qm", "chore(fr): run r", date="2026-12-01T11:00:00Z")
    _git(w.root, "push", "-q", "origin", BATCH)
    published = _git(w.root, "rev-parse", "HEAD")
    w.client.prs[REPO, 7]["head_oid"] = published
    merge = _git(w.origin, "commit-tree", f"{published}^{{tree}}", "-p", w.base, "-p", published,
                 "-m", "merge", date="2026-12-01T12:00:00Z")  # fmt: skip
    w.merge_ref(merge)
    w.client.commit_checks_by_sha[REPO, published] = _with(
        "green-head", "ci-ok", run_prs=[7], run_pr_bases={7: "main"},
        run_created_at="2026-12-01T12:00:05Z", check_run_id=CHECK_RUN + 9, run_id=99,
    )  # fmt: skip
    w.notice(merge, check_run=CHECK_RUN + 9)
    w.head = published
    return published


def test_a_lost_acknowledgement_survives_main_advancing_and_a_rebuilt_merge_ref(
    tmp_path: Path,
) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    _published(w)
    _rebuilt(w)
    assert ci.verify_ci(w.root, w.client, expected_base="main", recovery=witness) == witness


def test_a_lost_acknowledgements_base_must_be_its_merges_first_parent(tmp_path: Path) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    _published(w)
    tip = _rebuilt(w)
    forged = witness.replace(f"+{w.base};", f"+{tip};")
    with pytest.raises(ci.CiEvidenceRefused, match="first parent"):
        ci.verify_ci(w.root, w.client, expected_base="main", recovery=forged)


def test_a_lost_acknowledgements_base_must_stay_in_the_targets_history(tmp_path: Path) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    _published(w)
    other = _git(w.origin, "commit-tree", f"{w.base}^{{tree}}", "-m", "rewritten root")
    _git(w.origin, "update-ref", "refs/heads/main", other)
    with pytest.raises(ci.CiEvidenceRefused, match="history"):
        ci.verify_ci(w.root, w.client, expected_base="main", recovery=witness)


# ── the PR body (P1.T4.S2) ─────────────────────────────────────────────────


def test_the_pr_body_names_the_tested_base_and_the_queues_proof(tmp_path: Path) -> None:
    w = world(tmp_path)
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    line = _tests(w.root, _state(w, witness, step="deliver", unit="step/deliver"))
    assert line is not None
    assert f"merged with `{w.base}`, the base it tested" in line
    assert "the merge queue verifies the combination that lands" in line


def test_the_pr_body_reads_as_today_for_the_current_base_rule(tmp_path: Path) -> None:
    w = world(tmp_path, branch="feat/other")
    witness = ci.verify_ci(w.root, w.client, expected_base="main")
    line = _tests(w.root, _state(w, witness, step="deliver", unit="step/deliver"))
    assert line == f"CI (`ci-ok`) green on `{w.head}` merged with `{w.base}`."


def test_the_pr_body_names_a_queue_logs_base(tmp_path: Path) -> None:
    w = world(tmp_path)
    line = _tests(w.root, _state(w, _log(w, w.base), step="deliver", unit="step/deliver"))
    assert line is not None and f"`{w.base}`" in line and "merge queue" in line
