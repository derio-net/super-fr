"""A delivery ticket owns each public effect, even when tracking or the reply fails."""

from pathlib import Path

import pytest
from fr.artifacts.commit import StealthPushError
from fr.artifacts.paths import artifact_root
from fr.commands import pr_cmd
from fr.gh import GhError
from fr.git_policy import ask
from fr.placement import stealth
from fr.run.model import load_run_state
from fr.run.telemetry import Round

from tests.unit.fakes import FakeGhClient
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home
from tests.unit.test_solo_publication import advance, wait, workspace
from tests.unit.test_solo_tickets import SHAPE

__all__ = ["stealth_home"]

REPO = "derio-net/demo"
BRANCH = "feat/book"


def _delivery(tmp_path):
    shape = SHAPE.replace("id: edit", "id: deliver, agent: reader")
    wt, run = workspace(tmp_path, "stealth", shape=shape)
    git(wt, "commit", "--allow-empty", "-qm", "fix(book): make changes")
    assert advance(run).exit_code == 0
    return wt, run, Path(git(wt, "rev-parse", "--absolute-git-dir").strip()), wait(run)


def _approve(monkeypatch, gitdir, kind, result):
    request = ask.stored(gitdir, kind, BRANCH)
    assert result.exit_code == 2 and request and request.id in result.output, (
        result.exception,
        result.output,
    )
    q, a = f"publish {request.id}?", ask.approval_label(request.id)
    decision = Round(question_texts=(q,), answer_texts=(a,), answer_pairs=((q, a),))
    monkeypatch.setattr(ask, "answered_rounds_since", lambda *_: [decision])
    return request.id


def _claim(run, issued, *args):
    claimed = run(
        "run", "claim", "$run", "--step", "deliver", "--ticket", issued["ticket"],
        "--revision", issued["revision"], *args,
    )  # fmt: skip
    assert claimed.exit_code == 0, (claimed.exception, claimed.output)


def test_push_needs_a_current_attempt_and_its_own_revision(tmp_path, monkeypatch):
    wt, run, gitdir, issued = _delivery(tmp_path)
    first = _approve(monkeypatch, gitdir, "push", run("push"))
    _claim(run, issued, "--abandoned")
    stale = run("push")
    assert stale.exit_code == 2 and "current delivery ticket" in stale.output, stale.output
    assert not git(wt, "ls-remote", "--heads", "origin", BRANCH)

    assert advance(run).exit_code == 0
    replacement = wait(run)
    second = _approve(monkeypatch, gitdir, "push", run("push"))
    assert second != first and not git(wt, "ls-remote", "--heads", "origin", BRANCH)
    _claim(run, replacement, "--agent", "child")
    third = _approve(monkeypatch, gitdir, "push", run("push"))
    assert third != second and not git(wt, "ls-remote", "--heads", "origin", BRANCH)
    pushed = run("push")
    assert pushed.exit_code == 0, (pushed.exception, pushed.output)
    assert git(tmp_path / "origin.git", "rev-parse", BRANCH) == git(wt, "rev-parse", "HEAD")


@pytest.mark.parametrize("lost_reply", [True, False], ids=["lost-reply", "tracking-rejected"])
def test_only_the_proven_draft_can_be_recorded_on_retry(tmp_path, monkeypatch, lost_reply):
    wt, run, gitdir, issued = _delivery(tmp_path)
    _approve(monkeypatch, gitdir, "push", run("push"))
    pushed = run("push")
    assert pushed.exit_code == 0, (pushed.exception, pushed.output)
    product = git(wt, "rev-parse", "HEAD").strip()
    forge = FakeGhClient()
    monkeypatch.setattr(pr_cmd, "origin_slug", lambda _: REPO)
    monkeypatch.setattr(pr_cmd, "client_for", lambda _: forge)
    body = tmp_path / "summary"
    body.write_text("A correction.")

    def create():
        return run(
            "pr", "create", "--title", "Correction", "--body-file", str(body),
            "--ticket", issued["ticket"], "--revision", issued["revision"],
        )  # fmt: skip

    _approve(monkeypatch, gitdir, "pr", create())
    original = forge.create_pr

    def submit(repo, **kwargs):
        made = original(repo, **kwargs)
        forge.prs[repo, made["number"]]["head_oid"] = product
        if lost_reply:
            raise GhError("lost acknowledgement")
        return made

    def reject(*args, **kwargs):
        raise StealthPushError("tracking refused")

    monkeypatch.setattr(forge, "create_pr", submit)
    with monkeypatch.context() as patch:
        if not lost_reply:
            patch.setattr(stealth, "_push", reject)
        refused = create()
    assert refused.exit_code == 2 and "retry the identical" in refused.output, (
        refused.exception,
        refused.output,
    )
    assert load_run_state(wt, issued["run"]).pr is None
    assert wait(run)["revision"] == issued["revision"]
    # The request is spent, not permission to create a second PR. A new session
    # can recover the same effect without a second transcript or another write.
    monkeypatch.setattr(ask, "answered_rounds_since", lambda *_: None)
    [((repo, number), opened)] = forge.prs.items()
    body.write_text("Different summary.")
    changed = create()
    assert changed.exit_code == 2 and "payload differs" in changed.output, changed.output
    body.write_text("A correction.")
    forge.prs.clear()
    absent = create()
    assert absent.exit_code == 2 and "uncertain" in absent.output, absent.output
    if not lost_reply:
        # Even an identical replacement cannot stand for an acknowledged PR.
        forge.add_pr(
            repo, number + 1, title="Correction", body=body.read_text(), draft=True,
            head_ref=BRANCH, head_oid=product,
        )  # fmt: skip
        assert create().exit_code == 2
        forge.prs.clear()
    forge.prs[repo, number] = opened
    # A forge's draft marker is its adapter's to strip (`open_pr_identity`): the shared check
    # compares the title fr asked for, whatever host the URL names (l-simplicity-r11).
    with monkeypatch.context() as patch:
        patch.setitem(opened, "url", "https://gl.example/g/p/-/merge_requests/1")
        patch.setitem(opened, "title", "Draft: Correction")
        prefixed = create()
        assert prefixed.exit_code == 2 and "differs" in prefixed.output, prefixed.output
    for field, value in (("head_oid", "0" * 40), ("body", "other"), ("draft", False)):
        with monkeypatch.context() as patch:
            patch.setitem(opened, field, value)
            wrong = create()
            assert wrong.exit_code == 2 and "uncertain" in wrong.output, wrong.output
            assert load_run_state(wt, issued["run"]).pr is None
    recovered = create()
    assert recovered.exit_code == 0, (recovered.exception, recovered.output)
    assert load_run_state(wt, issued["run"]).pr == opened["url"]
    assert wait(run)["revision"] != issued["revision"]
    tracked = git(tmp_path / "track.git", "rev-parse", "main")
    assert tracked == git(artifact_root(wt), "rev-parse", "HEAD")
    assert git(tmp_path / "origin.git", "rev-parse", BRANCH).strip() == product
    assert sum(name == "create_pr" for name, _ in forge.calls) == 1
    assert ask.stored(gitdir, "pr", BRANCH) is None


def test_a_refused_create_names_its_intent_which_releases_it_after_inspection(tmp_path):
    """l-errors-r3: a create the forge refused leaves an intent every retry names, with how
    to release it once the forge shows no PR; a corrupt intent is said as such, not as an
    uncertain creation; with the intent released, the next create runs."""
    from fr.git_policy.draft import open_draft
    from fr.git_policy.push import PushRefusedError

    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "remote", "add", "origin", "https://example.invalid/derio-net/demo.git")
    gitdir = root / ".git"
    forge = FakeGhClient()
    forge.fail_on_mutation = 0  # the forge refuses the first create

    def create() -> dict:
        made, _ = open_draft(
            root, gitdir, forge, repo=REPO, run="r", ticket="t", revision="v", branch=BRANCH,
            head="a" * 40, target="main", title="Book", body="Summary.", approval=False,
        )  # fmt: skip
        return made

    intent = gitdir / "fr" / "drafts"
    for expected in ("configured failure", "no matching open draft"):
        with pytest.raises(PushRefusedError) as held:
            create()
        (path,) = intent.iterdir()
        assert expected in str(held.value) and f"delete {path} to release" in str(held.value)
    path.write_text("{not json")
    with pytest.raises(PushRefusedError, match="cannot be read") as corrupt:
        create()
    assert "uncertain" not in str(corrupt.value) and str(path) in str(corrupt.value)
    path.unlink()  # the operator saw no PR on the forge
    assert create()["number"] > 0
    assert sum(name == "create_pr" for name, _ in forge.calls) == 1
