"""Boundary publication against disposable local remotes, no forge writes."""

import json
from pathlib import Path

import pytest
from fr.artifacts.paths import artifact_root
from fr.git_policy import ask, push
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement import stealth
from fr.run.telemetry import Round

from tests.unit.settings_repo import feature_id_of, git, land_on_main, make_repo
from tests.unit.stealth_repo import make_tracking, stealth_home
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch
from tests.unit.test_run_cli import _invoke, _write_shape
from tests.unit.test_solo_stops import CLI

__all__ = ["stealth_home"]


def workspace(tmp_path, placement="repo", policy="", shape=CLI):
    root = make_repo(tmp_path)
    tracking = None
    if placement == "quiet":
        push_quiet_switch(root, QUIET + policy)
    elif placement == "stealth":
        tracking = stealth.parse_ref(f"{make_tracking(tmp_path)}@main")
    elif policy:
        land_on_main(root, "schema: 1\n" + policy)
    wt = HostWorktreeTarget(root).up(profile=None, branch="feat/book", stealth=tracking).worktree
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "solo", shape.replace("echo edited", "echo edited >> ../count"))
    rid = "book" if placement == "repo" else feature_id_of("book")

    def run(*args):
        return _invoke(wt, shipped, [arg.replace("$run", rid) for arg in args])

    args = ["--run-id", rid] if placement == "repo" else []
    result = run("run", "start", "solo", "--branch", "feat/book", *args)
    assert result.exit_code == 0, (result.exception, result.output)
    return wt, run


def wait(run):
    result = run("run", "status", "$run", "--json")
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)["unit"]


def advance(run):
    return run("run", "advance", "$run")


def reject(bare):
    hook = bare / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o700)
    return hook


@pytest.mark.parametrize("history", ["", "git:\n  history: squash-unpushed\n"])
def test_rejected_then_recovered_command_is_never_repeated(tmp_path, history):
    wt, run = workspace(tmp_path, policy=history)
    origin = tmp_path / "origin.git"
    hook = reject(origin)
    result = advance(run)
    assert result.exit_code == 2 and "publication" in result.output, (
        result.exception,
        result.output,
    )
    assert not (wt.parent / "second").exists()
    assert wait(run)["wake"] == "publication"
    hook.unlink()
    resumed = advance(run)
    assert resumed.exit_code == 0, (resumed.exception, resumed.output)
    assert (wt.parent / "count").read_text() == "edited\n"
    assert (wt.parent / "second").exists()
    assert git(origin, "rev-parse", "feat/book") == git(wt, "rev-parse", "HEAD")
    bodies = git(origin, "log", "--format=%B", "main..feat/book")
    assert bodies.count("Fr-Commit: boundary") == 2


def test_recovering_failure_publishes_without_repeating_the_command(tmp_path):
    wt, run = workspace(tmp_path, shape=CLI.replace("echo edited", "echo edited; exit 1"))
    origin = tmp_path / "origin.git"
    hook = reject(origin)
    assert advance(run).exit_code == 2
    hook.unlink()
    recovered = advance(run)
    assert recovered.exit_code == 2 and "published the failed result" in recovered.output, (
        recovered.output
    )
    assert (wt.parent / "count").read_text() == "edited\n"
    assert git(origin, "rev-parse", "feat/book") == git(wt, "rev-parse", "HEAD")
    assert not (wt.parent / "second").exists()


def test_committed_record_waits_in_all_projections_until_published(tmp_path):
    from tests.unit.test_run_cli import _brief_of
    from tests.unit.test_solo_tickets import SHAPE

    wt, run = workspace(
        tmp_path,
        shape=SHAPE.replace(
            "kind: cli, station: engine, run: echo ok", "kind: agent, station: writer, skill: write"
        ),
    )
    brief = _brief_of(advance(run).output)
    record = wt / brief["record"]["path"]
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(brief["record"]["template"])
    hook = reject(tmp_path / "origin.git")
    result = run("run", "resolve", "$run", "--step", "edit", "--record", str(record))
    assert result.exit_code == 2 and "publication pending" in result.output, result.output
    assert not record.exists() and "nothing applied" not in result.output
    assert wait(run)["wake"] == "publication"
    assert "publication pending" in run("run", "status", "$run").output
    idle = run("run", "check", "$run", "--idle")
    assert idle.exit_code == 0 and "publication pending" in idle.output, idle.output
    hook.unlink()
    assert _brief_of(advance(run).output)["step"] == "publish"


def test_remote_success_with_lost_ack_does_not_send_twice(tmp_path, monkeypatch):
    wt, run = workspace(tmp_path)
    original = push.run_git
    sent = []

    def lose(root, args, *rest, **kw):
        result = original(root, args, *rest, **kw)
        if args[0] == "push":
            sent.append(args)
            if len(sent) == 1:
                result.returncode = 1
                result.stderr = "ack lost"
        return result

    monkeypatch.setattr(push, "run_git", lose)
    assert advance(run).exit_code == 2
    assert wait(run)["wake"] == "publication"
    assert advance(run).exit_code == 0
    assert len(sent) == 2 and (wt.parent / "count").read_text() == "edited\n"


def test_changed_boundary_bytes_cannot_ride_the_old_request(tmp_path):
    wt, run = workspace(tmp_path)
    hook = reject(tmp_path / "origin.git")
    assert advance(run).exit_code == 2
    hook.unlink()
    from fr.run.model import run_path

    extra = run_path(wt, "other")
    extra.write_text("unrelated metadata")
    git(wt, "add", str(extra))
    git(wt, "commit", "--amend", "--no-edit", "-q")
    result = advance(run)
    assert result.exit_code == 2 and "conflicting boundary files" in result.output
    assert not git(wt, "ls-remote", "--heads", "origin", "feat/book")


@pytest.mark.parametrize("placement", ["repo", "quiet"])
def test_changed_product_does_not_ride_retry(tmp_path, placement):
    """l-tests-r3: the recorded product is what publishes. Under repo the code tree decides
    (a changed file), under quiet the head itself (even an empty commit moves it); either
    refuses naming the guard, and nothing is published or run."""
    wt, run = workspace(tmp_path, placement)
    hook = reject(tmp_path / "origin.git")
    assert advance(run).exit_code == 2
    hook.unlink()
    if placement == "repo":
        (wt / "book.txt").write_text("a different revision\n")
        git(wt, "add", "book.txt")
    git(wt, "commit", "--allow-empty", "-qm", "fix(book): different revision")
    result = advance(run)
    assert result.exit_code == 2, (result.exception, result.output)
    assert "product changed; restore the recorded revision" in result.output, result.output
    assert not (wt.parent / "second").exists()
    assert not git(wt, "ls-remote", "--heads", "origin", "feat/book")


def test_shared_quiet_rejection_holds_every_other_publisher(tmp_path):
    wt, run = workspace(tmp_path, "quiet")
    other = HostWorktreeTarget(tmp_path / "work").up(profile=None, branch="feat/other").worktree
    git(wt, "commit", "--allow-empty", "-qm", "fix(book): revised")
    bare = tmp_path / "origin.git"
    before = git(bare, "rev-parse", "fr")
    hook = reject(bare)
    result = advance(run)
    assert result.exit_code == 2 and "publication" in result.output, (
        result.exception,
        result.output,
    )
    hook.unlink()
    for checkout in (wt, other):
        result = _invoke(checkout, tmp_path / "shipped", ["push"])
        assert result.exit_code == 2 and "boundary" in result.output
    assert git(bare, "rev-parse", "fr") == before
    assert not git(wt, "ls-remote", "--heads", "origin", "feat/book")
    result = advance(run)
    assert result.exit_code == 0, (result.exception, result.output)
    assert git(bare, "rev-parse", "feat/book") == git(wt, "rev-parse", "HEAD")
    assert git(bare, "rev-parse", "fr") == git(artifact_root(wt), "rev-parse", "HEAD")


def test_quiet_state_only_requires_new_consent_at_same_head(tmp_path, monkeypatch):
    wt, run = workspace(tmp_path, "quiet", "git:\n  push: ask\n")
    gitdir = Path(git(wt, "rev-parse", "--absolute-git-dir").strip())
    result = advance(run)
    assert result.exit_code == 2 and "Approve " in result.output, (result.exception, result.output)
    first = ask.stored(gitdir, "push", "feat/book")
    assert first and first.id in result.output
    answer = f"Approve {first.id}"
    pair = (f"publish {first.id}?", answer)
    monkeypatch.setattr(
        ask,
        "answered_rounds_since",
        lambda *_: [Round(question_texts=(pair[0],), answer_texts=(answer,), answer_pairs=(pair,))],
    )
    again = advance(run)
    assert again.exit_code == 2 and "Approve " in again.output, (again.exception, again.output)
    second = ask.stored(gitdir, "push", "feat/book")
    assert second and second.id != first.id
    assert not git(wt, "ls-remote", "--heads", "origin", "feat/book")
    assert (
        git(tmp_path / "origin.git", "log", "--format=%B", "fr").count("Fr-Commit: boundary") == 1
    )


def test_stealth_push_does_not_authorize_a_draft_or_another_head(tmp_path, monkeypatch):
    from fr.commands import pr_cmd

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_solo_tickets import SHAPE

    wt, run = workspace(tmp_path, "stealth", shape=SHAPE.replace("id: edit", "id: deliver"))
    git(wt, "commit", "--allow-empty", "-qm", "fix(book): make changes")
    assert advance(run).exit_code == 0
    issued = wait(run)
    gitdir = Path(git(wt, "rev-parse", "--absolute-git-dir").strip())
    result = run("push")
    first = ask.stored(gitdir, "push", "feat/book")
    assert first and first.id in result.output, (result.exception, result.output)
    answer = f"Approve {first.id}"
    question = f"publish {first.id}?"
    approval = Round(
        question_texts=(question,), answer_texts=(answer,), answer_pairs=((question, answer),)
    )
    monkeypatch.setattr(ask, "answered_rounds_since", lambda *_: [approval])
    sent = run("push")
    assert sent.exit_code == 0, (sent.exception, sent.output)
    approved = git(wt, "rev-parse", "HEAD")
    assert git(tmp_path / "origin.git", "rev-parse", "feat/book") == approved
    body = tmp_path / "summary"
    body.write_text("A correction.")
    forge = FakeGhClient()
    monkeypatch.setattr(pr_cmd, "origin_slug", lambda _: "derio-net/demo")
    monkeypatch.setattr(pr_cmd, "client_for", lambda _: forge)
    result = run(
        "pr",
        "create",
        "--title",
        "Correction",
        "--body-file",
        str(body),
        "--ticket",
        issued["ticket"],
        "--revision",
        issued["revision"],
    )
    draft = ask.stored(gitdir, "pr", "feat/book")
    assert draft and draft.id != first.id and draft.id in result.output, result.output
    assert not forge.prs
    git(wt, "commit", "--allow-empty", "-qm", "fix(book): another correction")
    result = run("push")
    again = ask.stored(gitdir, "push", "feat/book")
    assert again and again.id != first.id and again.id in result.output, result.output
    assert git(tmp_path / "origin.git", "rev-parse", "feat/book") == approved


def test_stealth_never_offers_a_product_push_before_delivery(tmp_path):
    wt, run = workspace(tmp_path, "stealth")
    git(wt, "commit", "--allow-empty", "-qm", "fix(book): make changes")
    result = run("push")
    assert result.exit_code == 2 and "only during delivery" in result.output, result.output
    assert not git(wt, "ls-remote", "--heads", "origin", "feat/book")


def test_missing_local_stealth_code_holds_pickup_and_resume(tmp_path):
    wt, run = workspace(tmp_path, "stealth")
    git(wt, "commit", "--allow-empty", "-qm", "fix(book): local only")
    result = run("run", "advance", "$run", "--stop-after", "edit/one")
    assert result.exit_code == 0, (result.exception, result.output)
    # A second host has the tracking branch but only the original target code.
    git(wt, "branch", "local-save")
    git(wt, "switch", "-q", "--detach", "origin/main")
    git(wt, "branch", "-f", "feat/book", "origin/main")
    git(wt, "switch", "-q", "feat/book")
    assert "local product" in wait(run)["blockers"][0]
    assert run("run", "advance", "$run", "--continue").exit_code == 2
    assert not (wt.parent / "second").exists()


def test_stealth_keeps_the_result_when_tracking_rejects_it(tmp_path, monkeypatch):
    wt, run = workspace(tmp_path, "stealth")
    track = tmp_path / "track.git"
    original = stealth._push
    from fr.artifacts.commit import StealthPushError

    def reject_result(checkout, ref, **kwargs):
        if (wt.parent / "count").exists():
            raise StealthPushError("injected rejection")
        original(checkout, ref, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(stealth, "_push", reject_result)
        assert advance(run).exit_code == 2
    assert "Fr-Commit: boundary" in git(artifact_root(wt), "log", "-1", "--format=%B")
    retried = advance(run)
    assert retried.exit_code == 0, (retried.exception, retried.output)
    assert (wt.parent / "count").read_text() == "edited\n"
    assert git(track, "rev-parse", "main") == git(artifact_root(wt), "rev-parse", "HEAD")
    assert not git(wt, "ls-remote", "--heads", "origin", "feat/book")


def test_an_unreadable_publication_names_its_cause_without_the_checkout(
    tmp_path, monkeypatch
) -> None:
    """l-errors-r1: what could not be read is said (a unit exports it, so the checkout's path
    is not), never only "repair placement"."""
    from types import SimpleNamespace

    from fr.run import publication
    from fr.settings import SettingsError

    def unreadable(root: Path, state: object, reading: bool = False) -> None:
        raise SettingsError(f"{root}/.fr/settings.yaml: not YAML")

    monkeypatch.setattr(publication, "destination", unreadable)
    why = publication.waiting(tmp_path, SimpleNamespace(workflow="fr-goal@2"))  # type: ignore[arg-type]
    assert why == (
        "unreadable boundary publication (<checkout>/.fr/settings.yaml: not YAML); repair placement"
    )


def test_a_returned_ci_proof_that_moved_names_what_moved(tmp_path) -> None:
    """lens-batch-refusal-detail: a changed base names the old and new base, and a replaced
    proof names the proof its runs now give beside the recorded one."""
    from fr.run.ci_evidence import CiEvidenceRefused, _confirmed_proof

    root = make_repo(tmp_path)
    git(root, "commit", "-q", "--allow-empty", "-m", "receipt")
    tested = git(root, "rev-parse", "HEAD^").strip()
    head = git(root, "rev-parse", "HEAD").strip()

    class Checks:
        def commit_checks(self, repo: str, sha: str) -> list[dict[str, object]]:
            return [{"name": "ci", "status": "completed", "conclusion": "success",
                     "run_status": "completed", "run_conclusion": "success",
                     "run_id": 7, "run_attempt": 2}]  # fmt: skip

    original = f"ci:{tested}+b1;proof=m.{'0' * 64}"
    with pytest.raises(CiEvidenceRefused, match="base changed: b1 -> b2"):
        _confirmed_proof(root, Checks(), "o/r", 1, ["ci"], original, head, "b2")
    with pytest.raises(CiEvidenceRefused, match="was replaced: .* recorded proof is 000000000000"):
        _confirmed_proof(root, Checks(), "o/r", 1, ["ci"], original, head, "b1")


def test_a_forge_outage_while_revalidating_a_proof_is_not_pending_ci(monkeypatch) -> None:
    """l-errors-r8: a forge that cannot be read refuses (exit 2) naming the forge; only CI
    still running is pending (75)."""
    from types import SimpleNamespace

    from fr.run import proof_recovery, units
    from fr.run.ci_evidence import CiEvidenceRefused
    from fr.run.ticket_inputs import digest

    from tests.unit.fakes import FakeGhError

    terms = {"evidence": ["tests"], "emits": []}
    ticket = SimpleNamespace(
        id="t", number=1, refusal=None, effect="agent", terms=terms, product_head="h"
    )
    attempt = SimpleNamespace(ticket=ticket, outcome="done")
    state = SimpleNamespace(steps={"deliver": SimpleNamespace(emitted={})}, pr=None)
    monkeypatch.setattr(units, "unit_keys", lambda record: ["step/deliver"])
    monkeypatch.setattr(units, "attempts", lambda record, unit: [attempt])
    monkeypatch.setattr(units, "evidence_of", lambda record, unit: {"tests": "ci:w"})

    def outage(*_a: object) -> None:
        raise FakeGhError("HTTP 502")

    monkeypatch.setattr(proof_recovery, "_check", outage)
    with pytest.raises(CiEvidenceRefused, match="cannot read the forge .*HTTP 502"):
        proof_recovery.revalidate(Path("."), state, digest(("t", 1, "return")))  # type: ignore[arg-type]
