"""Phase-4 review fixes to the DevOps stage (spec 2026-10-22-fr-ops R15, p4-r1..r11)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.journal.model import JournalEntry, append_journal_entry, journal_path
from fr.ops.evidence import record_op
from fr.ops.gate import run
from fr.run.model import RunState, StepRecord, save_run_state
from typer.testing import CliRunner

from tests.unit.test_ops_gate import (
    HEAD,
    PLAN,
    SPEC,
    SPEC_SLUG,
    TIP,
    FakeForge,
    FakePrompt,
    _exec,
    _gate,
    _host,
    _record_stages,
    _tester_walked,
    auto_remote,
)
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture


def _outcome(root: Path, sid: str, kind: str = "discovery", **extra: object) -> None:
    entry = JournalEntry(kind=kind, scope="spec", id=sid, created="2026-10-22T10:00:00+00:00",
                         title=sid, body="x", **extra)  # type: ignore[arg-type]  # fmt: skip
    append_journal_entry(journal_path(root, "spec", SPEC_SLUG), SPEC_SLUG, entry)


# ----------------------------------------------- p4-r1: the ops profile is pinned


def test_a_pr_modified_ops_profile_is_refused_before_anything_comes_up(ops_root: Path) -> None:
    gate, host, *_ = _gate(ops_root)
    host.changed = [".devcontainer/ops/devcontainer.json"]
    result = run(gate)
    assert result.failed == 1 and result.code == 2
    assert ".devcontainer/ops/devcontainer.json" in result.why and "own PR" in result.why
    assert not any(a[:2] == ["isolation", "up"] for a, _ in host.calls)
    diff = next(a for a, _ in host.calls if a[:1] == ["diff"] and ".devcontainer/ops" in a)
    assert diff[1:3] == ["origin/main", HEAD]
    assert ".devcontainer/ops" in diff and ".devcontainer/fr-profiles.yaml" in diff
    assert ".fr/profiles.yaml" in diff


def test_a_reused_workspace_is_checked_too(ops_root: Path) -> None:
    gate, host, *_ = _gate(ops_root, up=True)
    host.changed = [".devcontainer/fr-profiles.yaml"]
    result = run(gate)
    assert result.failed == 1 and result.code == 2
    assert not any(a[:2] == ["isolation", "exec"] for a, _ in host.calls)


# ------------------ gh#1266: the PR's own diff, and only the default branch's profile


PROFILE = ".devcontainer/ops/devcontainer.json"


def test_a_profile_change_main_gained_is_not_blamed_on_an_open_pr(ops_root: Path) -> None:
    """The PR's own diff leaves the profile alone, but main moved it after the fork: the
    PR head's copy is older, so it is refused, as a rebase, never as the PR's change."""
    gate, host, *_ = _gate(ops_root)
    host.stale = {HEAD: [PROFILE]}
    result = run(gate)
    assert result.failed == 1 and result.code == 2
    assert "changes the ops profile" not in result.why
    assert PROFILE in result.why and "rebase PR #5 onto main" in result.why
    assert not any(a[:2] == ["isolation", "up"] for a, _ in host.calls)


def test_a_merged_pr_is_cut_from_the_default_branch_tip(ops_root: Path) -> None:
    """A merged PR's head can never be rebased, and running its stale profile is unsafe:
    stage 1 cuts from the default branch, which holds the PR, and stage 3 replays only
    the ops branch's own commits from that cut."""
    gate, host, tree, *_ = _gate(ops_root, forge=FakeForge(state="MERGED"))
    host.stale = {HEAD: [PROFILE]}  # the PR head's profile predates main's
    run(gate)
    up = next(a for a, _ in host.calls if a[:2] == ["isolation", "up"])
    assert up[up.index("--base") + 1] == TIP
    assert _host(ops_root).cut() == TIP and _host(ops_root).head() == HEAD
    diff_tip = ["diff-tip", "origin/main", TIP, ".devcontainer/ops",
                ".devcontainer/fr-profiles.yaml", ".fr/profiles.yaml"]  # fmt: skip
    assert diff_tip in [a for a, _ in host.calls]
    assert ("rebase", ("origin/main", TIP)) in tree.calls


def test_a_merged_pr_still_refuses_a_profile_it_changed_itself(ops_root: Path) -> None:
    gate, host, *_ = _gate(ops_root, forge=FakeForge(state="MERGED"))
    host.changed = [PROFILE]
    result = run(gate)
    assert result.failed == 1 and result.code == 2 and "changes the ops profile" in result.why
    assert not any(a[:2] == ["isolation", "up"] for a, _ in host.calls)


def test_a_merged_pr_reusing_a_stale_cut_is_refused(ops_root: Path) -> None:
    """A workspace cut from the head before the PR merged runs that head's profile; once
    main moved it, the workspace is re-cut, never reused."""
    gate, host, *_ = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    host.stale = {HEAD: [PROFILE]}
    result = run(gate)
    assert result.failed == 1 and result.code == 2
    assert PROFILE in result.why and "fr isolation down" in result.why
    assert not any(a[:2] == ["isolation", "exec"] for a, _ in host.calls)


def test_a_merged_pr_with_an_unresolvable_default_tip_is_refused(ops_root: Path) -> None:
    gate, host, *_ = _gate(ops_root, forge=FakeForge(state="MERGED"))
    host.tip = None
    result = run(gate)
    assert result.failed == 1 and result.code == 2
    assert not any(a[:2] == ["isolation", "up"] for a, _ in host.calls)


# --------------------------------- p4-r2: nothing the PR pre-commits closes anything


def test_pre_committed_done_entries_close_no_checked_op(ops_root: Path) -> None:
    for op in ("pre", "mut"):
        record_op(ops_root, "p", op=op, result="done", phase="pre-merge")
    gate, host, tree, *_ = _gate(ops_root)
    tree.snapshot_head()
    run(gate)
    argvs = [a for a, _ in host.calls]
    assert _exec("ops", "apply", "pre", "--plan", PLAN, "--yes") in argvs
    assert _exec("ops", "apply", "mut", "--plan", PLAN, "--yes", "--yes-mutating") in argvs


def test_the_merge_gate_reads_live_status_not_the_journal(ops_root: Path) -> None:
    _record_stages(ops_root, 1)
    for op in ("pre", "mut"):
        record_op(ops_root, "p", op=op, result="done", phase="pre-merge")
    gate, host, tree, forge, prompt, _ = _gate(ops_root, up=True)  # live rows: OPEN
    result = run(gate)
    assert result.failed == 2 and "pre-merge ops are still open" in result.why
    assert not [c for c in forge.calls if c[0] == "merge"]


def test_the_merge_confirmation_shows_the_live_state(ops_root: Path) -> None:
    _record_stages(ops_root, 1)
    gate, host, tree, forge, prompt, _ = _gate(ops_root, up=True, live_closed=True)
    host.how["mut"] = "checked"
    run(gate)
    release_q = next(a for a in prompt.asked if a.startswith("PASS ops-pre"))
    assert "pre: DONE" in release_q and "mut: DONE" in release_q


def test_a_pre_committed_attestation_closes_nothing(ops_root: Path) -> None:
    (ops_root / PLAN / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - {id: hand, summary: in a UI, phase: pre-merge}\n"
    )
    record_op(ops_root, "p", op="hand", result="attested", phase="pre-merge",
              attested_by="operator", reason="did it")  # fmt: skip
    gate, host, tree, *_ = _gate(ops_root)
    host.live = {"hand": "DONE"}
    host.how["hand"] = "attested"
    host.fail_apply = {"hand"}  # no apply: by hand, then attest on the ops branch
    tree.snapshot_head()
    result = run(gate)
    assert result.failed == 1 and "hand" in result.why


def test_an_attestation_added_on_the_ops_branch_closes_it(ops_root: Path) -> None:
    (ops_root / PLAN / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - {id: hand, summary: in a UI, phase: pre-merge}\n"
    )
    gate, host, tree, *_ = _gate(ops_root)
    tree.snapshot_head()  # nothing at the head
    record_op(ops_root, "p", op="hand", result="attested", phase="pre-merge",
              attested_by="operator", reason="did it")  # fmt: skip
    host.live = {"hand": "DONE"}
    host.how["hand"] = "attested"
    result = run(gate)
    assert result.failed != 1


def test_a_pre_committed_ran_outcome_is_asked_again(ops_root: Path) -> None:
    _outcome(ops_root, "test-plan-step-1")
    gate, host, tree, forge, prompt, _ = _gate(ops_root)
    tree.snapshot_head()
    run(gate)
    assert any(a.startswith("Test Plan step 1") for a in prompt.asked)
    rec = next(a for k, (a, _) in ((k, v) for k, v in tree.calls if k == "fr")
               if a[:2] == ["closeout", "outcome"])  # fmt: skip
    assert "--supersede" in rec
    assert "--no-discharge" in rec


@pytest.mark.parametrize("answer", ["ran it worked", "na it does not apply"], ids=["ran", "na"])
def test_l_tests_r1_a_stage_outcome_over_an_owed_step_never_discharges(
    ops_root: Path, answer: str
) -> None:
    """closeout-across-release R7: the DevOps stage is unchanged, so its outcome over an
    owed step records with `--no-discharge`, ran and n/a alike."""
    _outcome(ops_root, "test-plan-step-1", "owed")
    gate, host, tree, forge, prompt, _ = _gate(ops_root, prompt=FakePrompt(answers=[answer]))
    tree.snapshot_head()
    run(gate)
    assert any(a.startswith("Test Plan step 1") for a in prompt.asked)
    rec = next(a for k, (a, _) in ((k, v) for k, v in tree.calls if k == "fr")
               if a[:2] == ["closeout", "outcome"])  # fmt: skip
    assert ("--ran" if answer.startswith("ran") else "--na") in rec
    assert "--supersede" in rec and "--no-discharge" in rec


# ------------------------------------------------- p4-r3: an owed step recovers


def test_an_owed_step_then_a_ran_outcome_closes_it(ops_root: Path) -> None:
    from fr.ops.holds import gated_steps

    _outcome(ops_root, "test-plan-step-1", "owed")
    _outcome(ops_root, "test-plan-step-1-2", "discovery")
    steps = gated_steps(ops_root, _state_with_ops(), "ops-post")
    assert [k for _, k in steps] == ["discovery"]


def test_an_owed_step_resolved_fixed_closes_it(ops_root: Path) -> None:
    from fr.ops.holds import gated_steps

    _outcome(ops_root, "test-plan-step-1", "owed")
    _outcome(ops_root, "test-plan-step-1-fixed", "finding", resolves="test-plan-step-1",
             state="fixed")  # fmt: skip
    assert [k for _, k in gated_steps(ops_root, _state_with_ops(), "ops-post")] == ["discovery"]


def _state_with_ops() -> RunState:
    from tests.unit.test_ops_gate import _state

    return _state()


def test_stage_6_names_the_recovery_command_and_a_rerun_completes(ops_root: Path) -> None:
    gate, host, tree, forge, *_ = _gate(ops_root, prompt=FakePrompt(answers=["owed later"]))
    first = run(gate)
    assert first.failed == 6
    assert "fr isolation exec" in first.why and "--branch chore/ops-p" in first.why
    assert "fr closeout outcome --run run-1 --step 1" in first.why
    # R7: the printed recovery records as the stage does, without discharging
    assert "--supersede --no-discharge" in first.why
    _outcome(ops_root, "test-plan-step-1-2", "discovery")  # what that command records
    from fr.ops.gate import Gate

    second = run(
        Gate(gate.target, host, forge, FakePrompt(), [].append, _host(ops_root), auto_remote())
    )
    assert second.ok and second.ran == (6, 7, 8)


def test_closeout_outcome_supersedes_an_owed_step(tmp_path: Path, monkeypatch) -> None:
    import subprocess

    from fr.cli import app

    root = tmp_path / "r"
    (root / f"{ARTIFACT_ROOT}/specs").mkdir(parents=True)
    (root / SPEC).write_text("# S\n\n## Test Plan\n\n- [ops-post] walk it\n")
    steps = {"brainstorm": StepRecord(state="done", emitted={"spec": SPEC})}
    save_run_state(root, RunState(run="r1", workflow="fr-goal@1", branch="feat/x",
                   started="2026-10-22T00:00:00+00:00", cursor="deliver",
                   steps=steps))  # fmt: skip
    subprocess.run(["git", "init", "-q", "-b", "feat/x", str(root)], check=True)
    for k, v in (("user.email", "t@t"), ("user.name", "t")):
        subprocess.run(["git", "-C", str(root), "config", k, v], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "s"], check=True)
    monkeypatch.chdir(root)
    monkeypatch.setattr("fr.git.default_branch_answer", lambda root: False)  # R6: no remote here
    cli = CliRunner()
    base = ["closeout", "outcome", "--run", "r1", "--step", "1"]
    assert cli.invoke(app, [*base, "--owed", "--why", "later"]).exit_code == 0
    # An owed step may already be filed as an fr:owed issue: never overwritten silently.
    plain = cli.invoke(app, [*base, "--ran", "--evidence", "walked"])
    assert plain.exit_code != 0 and "already recorded" in plain.output
    done = cli.invoke(app, [*base, "--ran", "--evidence", "walked", "--supersede"])
    assert done.exit_code == 0, done.output
    again = cli.invoke(app, [*base, "--ran", "--evidence", "twice"])
    assert again.exit_code != 0 and "already recorded" in again.output
    forced = cli.invoke(app, [*base, "--na", "--reason", "x", "--supersede"])
    assert forced.exit_code == 0, forced.output
    text = journal_path(root, "spec", SPEC_SLUG).read_text()
    assert "id=test-plan-step-1-2 " in text and "id=test-plan-step-1-3 " in text


# ------------------------------------------- p4-r4: stage 8 files the open ends


def test_stage_8_archives_with_the_out_of_scope_ids(ops_root: Path) -> None:
    entry = JournalEntry(kind="finding", scope="plan", id="p9-r1",
                         created="2026-10-22T10:00:00+00:00", title="t", body="b",
                         state="open")  # fmt: skip
    path = journal_path(ops_root, "plan", "p")
    append_journal_entry(path, "p", entry)
    append_journal_entry(path, "p", JournalEntry(
        kind="finding", scope="plan", id="p9-r1-oos", created="2026-10-22T10:01:00+00:00",
        title="t", body="b", state="open", resolves="p9-r1", out_of_scope=True))  # fmt: skip
    gate, host, tree, forge, *_ = _gate(ops_root)
    _tester_walked(ops_root, forge)  # the last walker archives (R8)
    assert run(gate).ok
    args = [a for k, (a, _) in ((k, v) for k, v in tree.calls if k == "fr") if a[:1] == ["archive"]]
    assert args == [["archive", "--branch", "feat/x", "--issues", "plan/p/p9-r1"]]


def test_stage_8_files_nothing_without_a_tracker_or_findings(ops_root: Path) -> None:
    gate, host, tree, forge, *_ = _gate(ops_root)
    _tester_walked(ops_root, forge)  # the last walker archives (R8)
    assert run(gate).ok
    args = [a for k, (a, _) in ((k, v) for k, v in tree.calls if k == "fr") if a[:1] == ["archive"]]
    assert args == [["archive", "--branch", "feat/x", "--no-issues"]]


# ----------------------------------------------------- p4-r10: a ready refusal


def test_a_ready_refusal_surfaces_as_a_refusal(ops_root: Path) -> None:
    gate, host, *_ = _gate(ops_root)
    host.ready_code = 2
    result = run(gate)
    assert result.failed == 3 and result.code == 2 and "refused" in result.why


# ------------------------------------------- p4-r11: marked only once pushed


def test_a_failed_push_leaves_the_stage_not_done(ops_root: Path) -> None:
    """The first push is stage 3's (p4-r11 correction): it fails, stage 3 stays not done."""
    gate, host, tree, forge, *_ = _gate(ops_root)
    tree.push_error = "rejected"
    result = run(gate)
    assert result.failed == 3 and "rejected" in result.why
    assert 3 not in _host(ops_root).stages() and {1} <= _host(ops_root).stages()
    tree.push_error = None
    from fr.ops.gate import Gate

    again = run(
        Gate(gate.target, host, forge, FakePrompt(), [].append, _host(ops_root), auto_remote())
    )
    assert again.ok and again.ran[0] == 3


def test_a_stage_is_committed_then_pushed_then_marked(ops_root: Path) -> None:
    gate, host, tree, forge, *_ = _gate(ops_root)
    _tester_walked(ops_root, forge)  # stage 8 archives, so it is marked (p3-r1)
    seen: list[str] = []
    real_mark = gate.state.mark

    def mark(n: int, *, head: str | None = None, instance: str | None = None) -> None:
        seen.append(f"mark {n} after {tree.calls[-1][0]}")
        real_mark(n, head=head, instance=instance)

    gate.state.mark = mark  # type: ignore[method-assign]
    run(gate)
    assert seen[0] == "mark 1 after commit"  # pre-merge: a local commit only
    assert "mark 3 after push" in seen and "mark 8 after push" in seen


# ---------------- p4-r2 (addendum): every journal location the readers resolve


def _checkless(root: Path) -> None:
    (root / PLAN / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - {id: hand, summary: in a UI, phase: pre-merge}\n"
    )


def test_evidence_planted_in_the_archived_journal_closes_nothing(ops_root: Path) -> None:
    from fr.journal.model import archived_journal_path

    _checkless(ops_root)
    record_op(ops_root, "p", op="hand", result="attested", phase="pre-merge",
              attested_by="operator", reason="did it")  # fmt: skip
    live = journal_path(ops_root, "plan", "p")
    arch = archived_journal_path(ops_root, "plan", "p")
    arch.parent.mkdir(parents=True, exist_ok=True)
    live.rename(arch)  # the reader falls back to it
    gate, host, tree, *_ = _gate(ops_root)
    host.live, host.how["hand"], host.fail_apply = {"hand": "DONE"}, "attested", {"hand"}
    tree.snapshot_head()
    tree.head_files[arch.relative_to(ops_root).as_posix()] = arch.read_text()
    result = run(gate)
    assert result.failed == 1 and "hand" in result.why


def test_a_pr_touching_the_archived_journals_is_refused(ops_root: Path) -> None:
    gate, host, *_ = _gate(ops_root)
    host.changed = [f"{ARTIFACT_ROOT}/implemented/journals/plans/p.md"]
    result = run(gate)
    assert result.failed == 1 and result.code == 2
    assert "implemented/journals/plans/p.md" in result.why
    assert not any(a[:2] == ["isolation", "up"] for a, _ in host.calls)


def test_a_malformed_journal_at_the_head_is_a_refusal(ops_root: Path) -> None:
    gate, host, tree, *_ = _gate(ops_root)
    bad = "<!-- fr:journal kind=nope scope=plan id=x created=2026 -->\n### x\n"
    tree.head_files[f"{ARTIFACT_ROOT}/journals/plans/p.md"] = bad
    result = run(gate)
    assert result.failed == 1 and result.code == 2 and "journal" in result.why
    assert not any("apply" in a for a, _ in host.calls)


# ----------------------------- p4-r1 (addendum): the default branch is trusted


def test_a_pr_based_on_a_side_branch_is_refused(ops_root: Path) -> None:
    from tests.unit.test_ops_gate import FakeForge

    forge = FakeForge()
    forge.pr["base_ref"] = "side"
    gate, host, *_ = _gate(ops_root, forge=forge)
    result = run(gate)
    assert result.failed == 1 and result.code == 2 and "side" in result.why
    assert not any(a[:2] == ["isolation", "up"] for a, _ in host.calls)


def test_a_forge_and_origin_head_mismatch_is_refused(ops_root: Path) -> None:
    gate, host, *_ = _gate(ops_root)
    host.origin_default = "trunk"
    result = run(gate)
    assert result.failed == 1 and result.code == 2
    assert "trunk" in result.why and "main" in result.why


def test_the_profile_comparison_uses_the_trusted_branch(ops_root: Path) -> None:
    from tests.unit.test_ops_gate import FakeForge

    forge = FakeForge()
    forge.default, forge.pr["base_ref"] = "trunk", "trunk"
    gate, host, *_ = _gate(ops_root, forge=forge)
    host.origin_default = "trunk"
    run(gate)
    diff = next(a for a, _ in host.calls if a[:1] == ["diff"])
    assert diff[1] == "origin/trunk"


# ------------------------------- p4-r11 (correction): nothing pushed pre-merge


def test_nothing_is_pushed_before_the_merge_and_the_rebase(ops_root: Path) -> None:
    gate, host, tree, forge, *_ = _gate(ops_root)
    assert run(gate).ok
    calls = [k for k, _ in tree.calls]
    assert "push" in calls
    assert calls.index("push") > calls.index("rebase")
    assert 1 in _host(ops_root).stages() and 2 not in _host(ops_root).stages()  # R26


def test_pushes_carry_a_lease_on_the_last_pushed_sha(ops_root: Path) -> None:
    gate, host, tree, *_ = _gate(ops_root)
    assert run(gate).ok
    assert tree.leases[0] is None  # the first push creates the branch
    assert tree.leases[1:] and all(lease == HEAD for lease in tree.leases[1:])


PROOF_OP = (
    "schema_version: 1\nops:\n"
    "  - {id: rehearse, summary: rehearse it, phase: pre-merge, check: proof}\n"
)


def _proof_gate(ops_root: Path, *, before_head: bool):  # type: ignore[no-untyped-def]
    """The live row reads DONE (proof) in both cases; only WHEN the proof was recorded
    differs, so whatever the gate decides comes from the journal it reads (review d-r5)."""
    (ops_root / PLAN / "ops.yaml").write_text(PROOF_OP)

    def prove() -> None:
        record_op(ops_root, "p", op="rehearse", result="proof", phase="pre-merge",
                  attested_by="operator", reason="rehearsed on a mirror")  # fmt: skip

    if before_head:
        prove()
    gate, host, tree, *_ = _gate(ops_root)
    tree.snapshot_head()
    if not before_head:
        prove()
    host.live = {"rehearse": "DONE"}
    host.how["rehearse"] = "proof"
    _apply_needs_proof(host)
    return gate, host


def _apply_needs_proof(host) -> None:  # type: ignore[no-untyped-def]
    """What `fr ops apply` does to a proof op with no apply: exit 0, nothing recorded."""
    real = host.fr

    def fr(args, *, terminal=False):  # type: ignore[no-untyped-def]
        if "apply" in args and "rehearse" in args:
            return 0, "rehearse: no apply — do it by hand; then record its proof"
        return real(args, terminal=terminal)

    host.fr = fr


def test_a_proof_added_on_the_ops_branch_closes_it(ops_root: Path) -> None:
    gate, host = _proof_gate(ops_root, before_head=False)
    result = run(gate)
    assert result.failed != 1 and 1 in result.ran, result.why
    assert not any("apply" in a and "rehearse" in a for a, _ in host.calls)


def test_a_proof_carried_at_the_pr_head_closes_nothing(ops_root: Path) -> None:
    gate, host = _proof_gate(ops_root, before_head=True)
    result = run(gate)
    assert result.failed == 1 and "rehearse: DONE" in result.why, result.why


def test_an_unclosed_proof_op_names_fr_ops_prove(ops_root: Path) -> None:
    """review d-r1: a proof op with no apply is `needs-proof` (exit 0), so the stage reaches
    its not-closed message, which names the ops-workspace form of `fr ops prove`."""
    (ops_root / PLAN / "ops.yaml").write_text(PROOF_OP)
    gate, host, tree, *_ = _gate(ops_root)
    tree.snapshot_head()
    host.live = {"rehearse": "OPEN"}
    _apply_needs_proof(host)
    result = run(gate)
    assert result.failed == 1 and "rehearse: OPEN" in result.why
    assert "fr ops prove rehearse" in result.why and "<what proved it>" in result.why


# ---------------------------- gh#1983: an op only a person can close, and its dependents


def _phase(ops_root: Path, ops: str, live: dict[str, str], hand: dict[str, str | None]):  # type: ignore[no-untyped-def]
    """Stage 1 over *ops*. *hand* names the ops with nothing to run and the op whose apply
    makes their check pass (None: only a person does): for them the fake host answers as the
    real `fr ops apply` does, recording a DONE and else exiting 1 with the op's own text."""
    (ops_root / PLAN / "ops.yaml").write_text("schema_version: 1\nops:\n" + ops)
    gate, host, tree, *_, said = _gate(ops_root)
    tree.snapshot_head()
    host.live = live
    real, ran = host.fr, []

    def fr(args, *, terminal=False):  # type: ignore[no-untyped-def]
        args = list(args)
        if "apply" not in args:
            return real(args, terminal=terminal)
        op = args[args.index("apply") + 1]
        if op in hand and host.live[op] != "DONE":
            return 1, f"{op}: no apply — do it by hand: \x1b[1Aopen the page"
        ran.append(op)
        out = real(args, terminal=terminal)
        for other, after in hand.items():
            if after == op:
                host.live[other] = "DONE"
        return out

    host.fr = fr
    return gate, run(gate), ran, said


def test_a_manual_op_stops_with_its_steps_and_the_exact_attest_command(ops_root: Path) -> None:
    gate, result, ran, said = _phase(
        ops_root,
        "  - {id: hand, summary: in a UI, phase: pre-merge, commands: open the page}\n",
        {"hand": "UNVERIFIABLE"},
        {"hand": None},
    )
    assert result.failed == 1 and ran == [] and "exited 1" not in result.why
    assert gate.prompt.asked == []  # type: ignore[attr-defined]  # nothing runs: nothing to confirm
    assert any("open the page" in line and "\x1b" not in line for line in said)
    assert "open the page" not in result.why  # plan text never sits among fr's instructions
    assert "--branch chore/ops-p -- fr ops attest hand --plan" in result.why
    assert "fr ops gate --run run-1 --yes` again" in result.why


def test_a_manual_op_with_a_check_says_its_check_closes_it(ops_root: Path) -> None:
    _, result, _, _ = _phase(
        ops_root,
        "  - {id: land, summary: land it, phase: pre-merge, check: 'false', commands: merge it}\n",
        {"land": "OPEN"},
        {"land": None},
    )
    assert "land: do the steps printed for it above; it closes when its check passes" in result.why
    assert "attest" not in result.why and "prove" not in result.why


CHAIN = (
    "  - {id: verify, summary: only verifies, phase: pre-merge, check: 'x'NEEDS}\n"
    "  - {id: pre, summary: acts, phase: pre-merge, check: 'x', apply: y}\n"
    "  - {id: rotate, summary: acts unchecked, phase: pre-merge, check: 'x', apply: y,"
    " needs: [verify]}\n"
)


@pytest.mark.parametrize("needs", ["", ", needs: [pre]"])
def test_an_op_a_later_apply_closed_is_recorded(ops_root: Path, needs: str) -> None:
    """review d-r1: it read OPEN before anything ran; unrecorded, stage 6 holds it as never
    checked (gh#1293) after the stage that records it is done."""
    from fr.ops.holds import devops_blockers

    live = {"verify": "OPEN", "pre": "OPEN", "rotate": "OPEN"}
    _, result, ran, _ = _phase(ops_root, CHAIN.replace("NEEDS", needs), live, {"verify": "pre"})
    assert "verify" in ran
    held = devops_blockers(ops_root, _state_with_ops())
    assert not [b for b in held if "verify" in b]
    if needs:  # in needs order everything was seen done in one pass
        assert ran == ["pre", "verify", "rotate"] and result.failed != 1, result.why
    else:  # its dependent was passed over: the next run applies it
        assert "rotate: not run: it needs verify; the next run applies it" in result.why
        assert "verify:" not in result.why


def test_an_op_that_did_not_run_is_never_offered_a_closing_command(ops_root: Path) -> None:
    """review d-r2: attesting it would close it with its `apply:` never run."""
    _, result, ran, _ = _phase(
        ops_root,
        "  - {id: hand, summary: in a UI, phase: pre-merge}\n"
        "  - {id: rotate, summary: no check, phase: pre-merge, apply: y, needs: [hand]}\n"
        "  - {id: pre, summary: alone, phase: pre-merge, check: 'x', apply: y}\n",
        {"hand": "UNVERIFIABLE", "rotate": "UNVERIFIABLE", "pre": "OPEN"},
        {"hand": None},
    )
    assert ran == ["pre"]  # the stage goes on with the op that waits for nobody
    assert "rotate: not run: it needs hand" in result.why and "attest rotate" not in result.why


@pytest.mark.parametrize(
    ("state", "said"), [("ESCALATE", "already happening"), ("CANNOT-VERIFY", "could not run")]
)
def test_no_record_is_offered_for_an_op_that_refuses_one(
    ops_root: Path, state: str, said: str
) -> None:
    _, result, _, _ = _phase(
        ops_root, "  - {id: hand, summary: s, phase: pre-merge}\n", {"hand": state}, {"hand": None}
    )
    assert f"hand: {state}" in result.why and said in result.why
    assert "fr ops attest" not in result.why


def test_a_refusal_of_a_manual_op_still_ends_the_stage(ops_root: Path) -> None:
    """Exit 1 says the op is open; exit 2 is a refusal, never "left to the operator"."""
    (ops_root / PLAN / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - {id: hand, summary: s, phase: pre-merge}\n"
    )
    gate, host, *_ = _gate(ops_root)
    host.live = {"hand": "UNVERIFIABLE"}
    real = host.fr
    host.fr = lambda a, *, terminal=False: (
        (2, "refused") if "apply" in a else real(a, terminal=terminal)
    )
    result = run(gate)
    assert result.failed == 1 and "exited 2" in result.why


@pytest.mark.parametrize("after", [None, "pre"])
def test_a_passing_op_that_needs_an_open_one_is_left_alone(
    ops_root: Path, after: str | None
) -> None:
    """review d-r15: `fr ops apply` refuses it (exit 2) while its need is open, which ended
    the stage without a word on what closes that need. Read passing at the start, or only
    once another op ran."""
    (ops_root / PLAN / "ops.yaml").write_text(
        "schema_version: 1\nops:\n"
        "  - {id: hand, summary: in a UI, phase: pre-merge}\n"
        "  - {id: seen, summary: passes, phase: pre-merge, check: 'x', apply: y, needs: [hand]}\n"
        "  - {id: pre, summary: acts, phase: pre-merge, check: 'x', apply: y}\n"
    )
    gate, host, tree, *_ = _gate(ops_root)
    tree.snapshot_head()
    host.live = {"hand": "UNVERIFIABLE", "seen": "OPEN" if after else "DONE", "pre": "OPEN"}
    real = host.fr

    def fr(args, *, terminal=False):  # type: ignore[no-untyped-def]
        op = args[args.index("apply") + 1] if "apply" in args else None
        if op == "hand":
            return 1, "hand: no apply — do it by hand"
        if op == "seen":
            return 2, "op 'hand' is needed but not selected; bring it to DONE first"
        out = real(args, terminal=terminal)
        if op == after:
            host.live["seen"] = "DONE"
        return out

    host.fr = fr
    result = run(gate)
    assert "exited 2" not in result.why and "fr ops attest hand" in result.why


def test_an_escalating_manual_op_stops_the_stage_before_anything_else_runs(ops_root: Path) -> None:
    """review d-r20: "deal with that before anything else" comes before the other ops."""
    _, result, ran, _ = _phase(
        ops_root,
        "  - {id: hand, summary: s, phase: pre-merge}\n"
        "  - {id: pre, summary: acts, phase: pre-merge, check: 'x', apply: y}\n",
        {"hand": "ESCALATE", "pre": "OPEN"},
        {"hand": None},
    )
    assert result.failed == 1 and "already happening" in result.why and ran == []
