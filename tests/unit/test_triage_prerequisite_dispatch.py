"""`fr triage batch dispatch` of a batch with prerequisites (spec
2026-12-batch-prerequisite-ancestry R1-R8, R11, R13).

The clone is a real throwaway repository with an origin beside it (tmp_path); the forge is
`FakeGhClient` and the runner `FakeRunner`, so nothing reaches a real forge or runner. The
proof comes after the fetch and before the brief; with `--yes` the record is written before the
branch is made, and a hold at any point starts nothing and claims nothing.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import triage_batch_cmd
from fr.gh import GhError
from fr.ghclient import UnsupportedForgeOperation
from fr.isolation.requires import Landing, record, required
from fr.triage import batch_dispatch
from fr.triage.batch_dispatch import render_brief
from fr.triage.gitseam import Checkout, GitError
from fr.triage.model import Facts, Issue, PullRequest, load_judgements
from fr.triage.prerequisites import PrerequisiteHoldError, StartProof, continuing
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient
from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_prerequisites import Origin, commit, git, origin
from tests.unit.triage_writer import confirm_writer

REPO = "derio-net/super-fr"
BRANCH = "feat/batch-dep"

JUDGEMENTS = """\
schema: 21
tiers:
  - {n: 1, title: Now}
issues:
  super-fr#575: {tier: 1}
  super-fr#577: {tier: 1}
  super-fr#420: {tier: 1}
batches:
  - id: pre
    title: The prerequisite
    ids: ["super-fr#575"]
    events:
      - {kind: dispatch, at: "2026-12-29T10:00:00Z", runner: fake, handle: h,
         branch: feat/batch-pre}
  - id: dep
    title: The dependent
    ids: ["super-fr#577"]
    after: [pre]
    launch: {runner: fake, harness: claude, model: claude-opus-5-5}
  - id: free
    title: No prerequisite
    ids: ["super-fr#420"]
    launch: {runner: fake, harness: claude, model: claude-opus-5-5}
"""


class Clone(Checkout):
    """A real clone whose origin is a path, presented as REPO's."""

    def origin_repo(self) -> str | None:
        return REPO


def _facts() -> Facts:
    def issue(n: int, state: str) -> Issue:
        return Issue(
            repo=REPO,
            number=n,
            title=f"issue {n}",
            state=state,  # type: ignore[arg-type]
            url=f"https://github.com/{REPO}/issues/{n}",
            author_association="OWNER",
        )

    merged = PullRequest(
        repo=REPO,
        number=10,
        title="pre",
        state="MERGED",
        is_draft=False,
        url=f"https://github.com/{REPO}/pull/10",
        head_ref="feat/batch-pre",
        head_oid="0" * 40,
        author="operator",
        cross_repo=False,
        created_at="2026-12-29T11:00:00Z",
    )
    return Facts(
        viewer="operator",
        schema=22,
        scope="derio-net--super-fr",
        kind="repo",
        collected_at="2026-12-30T09:00:00+00:00",
        repos=[REPO],
        issues=[issue(575, "closed"), issue(577, "open"), issue(420, "open")],
        prs=[merged],
        config={},
    )


@pytest.fixture
def world(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Origin, FakeGhClient, FakeRunner]:
    for key, value in {
        "HOME": str(tmp_path / "home"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "XDG_CONFIG_HOME": str(tmp_path / "home" / ".config"),
    }.items():
        monkeypatch.setenv(key, value)
    (tmp_path / "gitcfg").write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitcfg"))
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@t")
    o = origin(tmp_path)
    state = confirm_writer(tmp_path / "state", REPO)
    (state / "judgements.yaml").write_text(JUDGEMENTS, encoding="utf-8")
    (state / "facts.json").write_text(json.dumps(_facts().to_json()), encoding="utf-8")
    client = FakeGhClient()
    for n in (575, 577, 420):
        client.add_issue(REPO, n)
    runner = FakeRunner()
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: client)
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: Clone(o.clone))
    return state, o, client, runner


def _land(o: Origin, client: FakeGhClient, *, base: str = "main") -> str:
    _, landing = o.land("feat/batch-pre")
    client.add_pr(
        REPO, 10, state="MERGED", merge_commit=landing, head_ref="feat/batch-pre", base_ref=base
    )
    return landing


def _dispatch(state: Path, *args: str) -> tuple[int, str]:
    result = CliRunner().invoke(
        app, ["triage", "batch", "dispatch", *args, "--repo", REPO, "--dir", str(state)]
    )
    return result.exit_code, result.output


def _flat(text: str) -> str:
    return " ".join(text.split())


def _record(o: Origin) -> list[str]:
    res = subprocess.run(
        ["git", "-C", str(o.clone), "config", "--get-all", f"branch.{BRANCH}.fr-requires"],
        capture_output=True,
        text=True,
    )
    return res.stdout.split()


def _branch(o: Origin) -> str:
    return git(o.clone, "branch", "--list", BRANCH)


def _claims(client: FakeGhClient) -> list[Any]:
    return [kw for name, kw in client.calls if name == "comment_issue"]


def test_without_yes_a_hold_is_reported_and_no_brief_is_printed(world: Any) -> None:
    state, o, client, runner = world
    landing = _land(o, client)
    git(o.dev, "push", "-q", "origin", "+HEAD~1:main")  # origin's main loses the landing
    code, out = _dispatch(state, "dep")
    text = _flat(out)
    assert code == 2, out
    assert "batch 'dep' is held: prerequisite pre is not proven (not-landed)" in text
    assert text.endswith("To recover: run the same command again")  # no pass comes (p2-r23)
    assert landing in text and "brief:" not in out and runner.calls == []
    assert _branch(o) == "" and _record(o) == []


def test_without_yes_the_brief_names_the_landings_and_the_way_in(world: Any) -> None:
    state, o, client, runner = world
    landing = _land(o, client)
    code, out = _dispatch(state, "dep")
    assert code == 0, out
    assert f"`{landing}` (batch `pre`)" in out
    assert f"fr isolation up --branch {BRANCH} --requires {landing}" in _flat(out)
    assert _branch(o) == "" and _record(o) == [] and runner.calls == []  # nothing written


def test_with_yes_the_record_then_the_branch_at_the_fetched_default_commit(world: Any) -> None:
    state, o, client, runner = world
    landing = _land(o, client)
    tip = git(o.dev, "rev-parse", "main")
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 0, out
    assert git(o.clone, "rev-parse", BRANCH) == tip
    assert _record(o) == [landing, "pre"]
    assert git(o.clone, "config", f"branch.{BRANCH}.fr-start") == tip
    [item] = runner.dispatched
    assert f"--requires {landing}" in item.payload["brief"]
    assert load_judgements(state / "judgements.yaml").batches[1].events[-1].kind == "dispatch"


def test_an_existing_branch_that_holds_the_landing_is_left_as_it_is(world: Any) -> None:
    state, o, client, runner = world
    _land(o, client)
    git(o.clone, "fetch", "-q", "origin")
    git(o.clone, "branch", BRANCH, "origin/main")
    git(o.clone, "switch", "-q", BRANCH)
    mine = commit(o.clone, "work-in-progress")
    git(o.clone, "switch", "-q", "main")
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 0, out
    assert git(o.clone, "rev-parse", BRANCH) == mine and len(runner.dispatched) == 1


def test_a_stale_branch_is_held_and_nothing_is_claimed_or_launched(world: Any) -> None:
    state, o, client, runner = world
    git(o.clone, "branch", BRANCH)  # made before the landing
    old = git(o.clone, "rev-parse", BRANCH)
    _land(o, client)
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 2 and "(stale-start)" in _flat(out)
    assert git(o.clone, "rev-parse", BRANCH) == old
    assert runner.dispatched == [] and _claims(client) == []


def test_a_branch_that_appears_stale_between_the_proof_and_the_launch_is_a_hold(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The proof was made with no branch; one appears, lacking the landing, before the record
    is written: the command exits 2, and the driver's form raises its own hold."""
    state, o, client, runner = world
    old = git(o.clone, "rev-parse", "HEAD")
    _land(o, client)
    made = Checkout.make_branch

    def raced(self: Checkout, branch: str, commit_: str) -> None:
        git(o.clone, "branch", branch, old)  # someone else made it meanwhile
        made(self, branch, commit_)

    monkeypatch.setattr(Checkout, "make_branch", raced)
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 2 and "is held" in out
    assert "run the same command again" in _flat(out) and "next pass" not in out  # p2-r23
    assert runner.dispatched == [] and _claims(client) == []
    assert _record(o)[0] and git(o.clone, "rev-parse", BRANCH) == old  # never moved
    judgements = load_judgements(state / "judgements.yaml")
    facts = Facts.model_validate(json.loads((state / "facts.json").read_text()))
    with pytest.raises(PrerequisiteHoldError) as held:
        batch_dispatch.dispatch_batch(
            state,
            facts,
            judgements,
            judgements.batches[1],
            yes=True,
            read_errors=True,
            ports=triage_batch_cmd.command_ports(),
        )
    assert "(stale-start)" in held.value.reason and runner.dispatched == []


def test_a_stop_after_the_record_launches_once_on_the_next_run(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, o, client, runner = world
    landing = _land(o, client)

    def stopped(self: Checkout, branch: str, commit_: str) -> None:
        raise GitError("the driver stopped here")

    with monkeypatch.context() as m:
        m.setattr(Checkout, "make_branch", stopped)
        code, _ = _dispatch(state, "dep", "--yes")
    assert code == 2 and _record(o) == [landing, "pre"] and _branch(o) == ""
    assert runner.dispatched == []
    code, out = _dispatch(state, "dep", "--yes")  # the record is found again; the branch is made
    assert code == 0, out
    assert len(runner.dispatched) == 1 and _record(o) == [landing, "pre"]
    code, out = _dispatch(state, "dep", "--yes")  # after the launch: never a second one
    assert code == 2 and "never started twice" in _flat(out) and len(runner.dispatched) == 1


def test_a_stop_after_the_branch_launches_once_from_it(world: Any) -> None:
    state, o, client, runner = world
    landing = _land(o, client)
    git(o.clone, "fetch", "-q", "origin")
    tip = git(o.clone, "rev-parse", "origin/main")
    git(o.clone, "config", "--add", f"branch.{BRANCH}.fr-requires", f"{landing} pre")
    git(o.clone, "branch", "--no-track", BRANCH, tip)  # what a stop after the branch leaves
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 0, out
    assert git(o.clone, "rev-parse", BRANCH) == tip and len(runner.dispatched) == 1


def test_a_remote_runner_reads_no_start_writes_nothing_and_briefs_requires(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, o, client, runner = world
    monkeypatch.setattr(batch_dispatch, "worker_remedy", lambda: None)
    git(o.clone, "branch", BRANCH)  # a stale local branch a local start would be
    landing = _land(o, client)
    code, out = _dispatch(state, "dep", "--yes", "--to", "claude-cloud")
    assert code == 0, out
    [item] = runner.dispatched
    brief = _flat(item.payload["brief"])
    assert f"5. Enter isolation with `fr isolation up --branch {BRANCH} --requires {landing}`" in (
        brief
    )
    assert _record(o) == []  # the worker records it in its own clone


def test_a_batch_with_no_prerequisites_gets_no_branch_no_record_and_no_forge_read(
    world: Any,
) -> None:
    state, o, client, runner = world
    _land(o, client)
    code, out = _dispatch(state, "free", "--yes")
    assert code == 0, out
    assert git(o.clone, "branch", "--list", "feat/batch-free") == ""
    assert ("pr_view", {"repo": REPO, "number": 10}) not in client.calls
    assert "--requires" not in runner.dispatched[0].payload["brief"]


def test_the_brief_of_a_batch_with_no_proof_is_byte_identical() -> None:
    from tests.unit.test_triage_batch_dispatch import JUDGEMENTS as PLAIN
    from tests.unit.test_triage_batch_dispatch import _facts as plain_facts

    judgements = load_judgements_text(PLAIN)
    batch, facts = judgements.batches[0], plain_facts()
    kw: dict[str, Any] = {"repo": REPO, "closing_refs": ["Refs #577"], "reserved_version": None}
    for runner in (None, "claude-cloud"):
        assert render_brief(batch, judgements, facts, runner=runner, **kw) == render_brief(
            batch, judgements, facts, runner=runner, prerequisites=None, **kw
        )
        empty = StartProof(batch.id, "feat/batch-lifecycle", local=True)
        assert render_brief(batch, judgements, facts, runner=runner, **kw) == render_brief(
            batch, judgements, facts, runner=runner, prerequisites=empty, **kw
        )


def test_a_waived_prerequisite_is_named_as_waived_without_its_reason() -> None:
    from tests.unit.test_triage_batch_dispatch import JUDGEMENTS as PLAIN
    from tests.unit.test_triage_batch_dispatch import _facts as plain_facts

    judgements = load_judgements_text(PLAIN)
    proof = StartProof("lifecycle", "feat/batch-lifecycle", local=True, waived=("old",))
    brief = render_brief(
        judgements.batches[0],
        judgements,
        plain_facts(),
        repo=REPO,
        closing_refs=["Refs #577"],
        reserved_version=None,
        prerequisites=proof,
    )
    assert "- Waived prerequisites, whose landings it starts without: `old`." in brief
    assert "--requires" not in brief


def load_judgements_text(text: str) -> Any:
    import yaml
    from fr.triage.model import Judgements

    return Judgements.model_validate(yaml.safe_load(text))


# ------------------------------------------- the rule the pass asks (Phase 2 review)


def _facts_with(**pr: Any) -> Facts:
    base = _facts()
    return base.model_copy(update={"prs": [base.prs[0].model_copy(update=pr)]})


def _write_facts(state: Path, f: Facts) -> None:
    (state / "facts.json").write_text(json.dumps(f.to_json()), encoding="utf-8")


@pytest.mark.parametrize(
    "case", ["ops-post", "ops-post-waived", "partial", "partial-waived-ops-post", "unread"]
)
def test_hand_dispatch_asks_the_rule_the_pass_asks(world: Any, case: str) -> None:
    """p2a-r2, p2b-r1, l-tests-r4: `batch dispatch` refuses a dependent whose prerequisite owes
    its post-merge ops (a waiver does not cover them, of a merged or a partial one), has an open
    member, or whose typed obligations cannot be read; nothing is claimed, recorded or
    launched, and `batch list` shows the prerequisite waiting."""
    state, o, client, runner = world
    _land(o, client)
    if case.startswith("ops-post"):
        _write_facts(state, _facts_with(labels=["gate:ops-post"]))
    if case == "ops-post-waived":
        text = (state / "judgements.yaml").read_text()
        text = text.replace(
            "    after: [pre]\n",
            "    after: [pre]\n    waivers:\n      - {prerequisite: pre, stage: merged, "
            'reason: ops later, at: "2026-12-30T10:00:00Z"}\n',
        )
        (state / "judgements.yaml").write_text(text)
    if case.startswith("partial"):
        text = (state / "judgements.yaml").read_text()
        text = text.replace('ids: ["super-fr#575"]', 'ids: ["super-fr#575", "super-fr#576"]')
        text = text.replace("  super-fr#575: {tier: 1}\n", "  super-fr#575: {tier: 1}\n"
                            "  super-fr#576: {tier: 1}\n")  # fmt: skip
        (state / "judgements.yaml").write_text(text)
        f = _facts() if case == "partial" else _facts_with(labels=["gate:ops-post"])
        issue = f.issues[0].model_copy(update={"number": 576, "state": "open"})
        _write_facts(state, f.model_copy(update={"issues": [*f.issues, issue]}))
        client.add_issue(REPO, 576)
    if case == "partial-waived-ops-post":
        text = (state / "judgements.yaml").read_text()
        text = text.replace(
            "    after: [pre]\n",
            "    after: [pre]\n    waivers:\n      - {prerequisite: pre, stage: partial, "
            'reason: the rest later, at: "2026-12-30T10:00:00Z"}\n',
        )
        (state / "judgements.yaml").write_text(text)
    if case == "unread":
        real = client.list_issue_comments

        def down(repo: str, number: int) -> Any:  # the merged prerequisite's PR alone
            if number == 10:
                raise GhError("HTTP 502 the forge is down")
            return real(repo, number)

        client.list_issue_comments = down  # type: ignore[method-assign]
    code, out = _dispatch(state, "dep", "--yes")
    flat = " ".join(out.split())
    assert code == 2, out
    assert "batch 'dep'" in flat and "waits" in flat, out
    why = {
        "ops-post": "its post-merge ops are owed: gate:ops-post not passed",
        "ops-post-waived": "its post-merge ops are owed: gate:ops-post not passed",
        "partial": "pre",
        "partial-waived-ops-post": "its post-merge ops are owed: gate:ops-post not passed",
        "unread": "cannot be read",
    }[case]
    assert why in flat, out
    if case == "partial-waived-ops-post":  # the facts form of the rule (`dependency_state`)
        listed = CliRunner().invoke(
            app, ["triage", "batch", "list", "--repo", REPO, "--dir", str(state)]
        )
        assert "after pre(waiting)" in listed.output, listed.output
    if case == "unread":  # l-errors-r4: its cause, and a command's own way on
        assert "cannot be read (HTTP 502 the forge is down)" in flat, out
        assert "run the same command again" in flat and "next pass" not in flat, out
        assert "(GitLab, Gitea) never answers" in flat, out
    assert runner.dispatched == [] and git(o.clone, "branch", "--list", BRANCH) == ""


def test_a_malformed_record_value_is_held_with_the_command_that_removes_it(world: Any) -> None:
    """l-errors-r6: running the command again never helps; the printed command removes that
    value, and the dispatch run again then launches the batch."""
    state, o, client, runner = world
    _land(o, client)
    git(o.clone, "config", "--add", f"branch.{BRANCH}.fr-requires", "not a landing")
    code, out = _dispatch(state, "dep", "--yes")
    flat = _flat(out)
    assert code == 2 and runner.dispatched == [], out
    command = flat.split("remove it with `", 1)[1].split("`")[0]
    assert flat.split(command, 1)[1].startswith("`, then run the same command again"), out
    subprocess.run(shlex.split(command), check=True, capture_output=True)
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 0 and len(runner.dispatched) == 1, out


def test_a_landing_the_record_already_names_is_proven_too(world: Any) -> None:
    """l-tests-r9: an entry `--requires` added (no label) that origin's default branch lacks
    holds the dispatch, which would launch a worker isolation then refuses."""
    state, o, client, runner = world
    _land(o, client)
    git(o.dev, "switch", "-q", "-c", "side", "main")
    side = commit(o.dev, "side")
    git(o.dev, "push", "-q", "origin", "side")
    git(o.clone, "fetch", "-q", "origin")
    git(o.clone, "config", "--add", f"branch.{BRANCH}.fr-requires", side)
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 2 and side in out and runner.dispatched == [], out
    assert _branch(o) == ""


HEAD = "e" * 40
"""The prerequisite's PR head, as the forge's view names it (collect reads none for a merged
PR): the landing its typed obligations are read at."""


def typed(client: FakeGhClient, number: int, *, passed: bool, repo: str = REPO) -> None:
    """*repo*'s PR #*number*'s trusted markers: `ops-post@prod` owed (spec
    2026-12-batch-workflow-solo §D), and passed at the PR's head when *passed*."""
    from fr.verification.labels import Qualifier, gate_pass_comment
    from fr.verification.lifecycle import Owed, owed_marker

    digest = "a" * 64
    bodies = [owed_marker(Owed("r1", digest, False, ("ops-post@prod",)))]
    if passed:
        bodies.append(gate_pass_comment("ops-post@prod", "walked",
                                        qualifier=Qualifier("r1", HEAD, digest)))  # fmt: skip
    client.issue_comments[(repo, number)] = [
        {"author": "maintainer", "association": "MEMBER", "id": i, "body": body}
        for i, body in enumerate(bodies, 1)
    ]


@pytest.mark.parametrize("passed", [False, True])
def test_owed_typed_obligations_hold_hand_dispatch_and_adopt(world: Any, passed: bool) -> None:
    """l-tests-r3: the prerequisite's merged PR owes `ops-post@prod` by its trusted markers,
    whatever its labels say: `batch dispatch` and `batch adopt`'s proof hold the dependent;
    once passed at the PR's head (read from the forge), both let it through."""
    from fr.triage.prerequisites import adopt_proof

    state, o, client, runner = world
    _land(o, client)
    client.prs[(REPO, 10)]["head_oid"] = HEAD
    _write_facts(state, _facts_with(head_oid=""))  # collect reads no head of a merged PR
    typed(client, 10, passed=passed)
    owed = "its post-merge ops are owed: ops-post@prod (r1) not passed"
    judgements = load_judgements(state / "judgements.yaml")
    facts = Facts.model_validate_json((state / "facts.json").read_text())
    dep = next(b for b in judgements.batches if b.id == "dep")
    proof = adopt_proof(dep, judgements.batches, facts, Clone(o.clone), REPO, client, at=None,
                        scope=())  # fmt: skip
    assert proof is not None
    assert (proof.reason is None) is passed and (passed or owed in str(proof.reason)), proof
    code, out = _dispatch(state, "dep", "--yes")
    assert (code == 0 and len(runner.dispatched) == 1) is passed, out
    assert passed or owed in _flat(out), out


def test_a_cancelled_batchs_stale_branch_on_origin_follows_its_steps_to_a_launch(
    world: Any,
) -> None:
    """p2a-r4: a cancelled batch whose old branch is on origin alone and lacks the landing:
    dispatch holds it with steps; followed as printed, the next dispatch launches it."""
    state, o, client, runner = world
    text = (state / "judgements.yaml").read_text()
    text = text.replace(
        "    after: [pre]\n",
        "    after: [pre]\n    events:\n"
        '      - {kind: dispatch, at: "2026-12-29T09:00:00Z", runner: fake, handle: h0,'
        f" branch: {BRANCH}}}\n"
        '      - {kind: cancel, at: "2026-12-29T09:30:00Z", reason: dropped}\n',
    )
    (state / "judgements.yaml").write_text(text)
    git(o.dev, "switch", "-q", "-c", BRANCH, "main")
    commit(o.dev, "old-work")
    git(o.dev, "push", "-q", "origin", BRANCH)
    git(o.dev, "switch", "-q", "main")
    _land(o, client)
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 2, out
    flat = _flat(out)
    assert "(stale-start)" in flat and runner.dispatched == []
    steps = flat.split("To recover: ", 1)[1]
    assert "push" not in steps and "branch -D" not in steps and "--force" not in steps
    for line in re.findall(r"`([^`]+)`", steps):
        if line.startswith("fr ") or line.endswith("commit --no-edit"):
            continue
        subprocess.run(line, shell=True, check=True, capture_output=True)
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 0, out
    assert len(runner.dispatched) == 1


def test_a_forge_error_with_a_token_is_printed_clean(world: Any) -> None:
    """p2b-r2: `batch dispatch` prints a hold's forge text with its token masked and its
    terminal control characters made visible."""
    state, o, client, runner = world
    _land(o, client)
    secret = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
    real = client.pr_view

    def leaky(repo: str, number: int) -> Any:
        if number == 10:
            raise GhError(f"https://x-access-token:{secret}@github.com/x \x1b[31mred\u202e")
        return real(repo, number)

    client.pr_view = leaky  # type: ignore[method-assign]
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 2, out
    assert "(landing-unread)" in out and secret not in out
    assert "\x1b" not in out and "\u202e" not in out and runner.dispatched == []


# ------------------------------------------------- the reissued review (p2-r9, p2-r12, p2-r14)


def _events(state: Path, *events: str) -> None:
    """dep's own events, *events* (YAML flow lines), before any dispatch of this test."""
    text = (state / "judgements.yaml").read_text()
    lines = "".join(f"      - {e}\n" for e in events)
    text = text.replace("    after: [pre]\n", f"    after: [pre]\n    events:\n{lines}", 1)
    (state / "judgements.yaml").write_text(text)


CANCELLED = (
    f'{{kind: dispatch, at: "2026-12-29T09:00:00Z", runner: fake, handle: h0, branch: {BRANCH}}}',
    '{kind: cancel, at: "2026-12-29T09:30:00Z", reason: dropped}',
)


def _run_printed(command: str) -> Any:
    args = shlex.split(command)
    assert args[0] == "fr"
    return CliRunner().invoke(app, args[1:])


def test_the_printed_edit_frees_a_cancelled_dependent_to_be_dispatched(world: Any) -> None:
    """p2-r9: a cancelled dependent whose prerequisite's typed obligations can never be read
    is refused with `batch edit … --no-after`; run as printed, it is accepted, and the next
    dispatch launches the batch."""
    state, o, client, runner = world
    _events(state, *CANCELLED)
    _land(o, client)
    real = client.list_issue_comments

    def gitea(repo: str, number: int) -> Any:
        if number == 10:
            raise UnsupportedForgeOperation("list_issue_comments", "gitea")
        return real(repo, number)

    client.list_issue_comments = gitea  # type: ignore[method-assign]
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 2, out
    [edit] = [c for c in re.findall(r"`([^`]+)`", _flat(out)) if c.startswith("fr triage batch")]
    assert edit.startswith("fr triage batch edit dep --no-after")
    result = _run_printed(edit)
    assert result.exit_code == 0, result.output
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 0, out
    assert len(runner.dispatched) == 1


def test_an_edit_that_removes_a_prerequisite_takes_its_landing_out_of_the_record(
    world: Any,
) -> None:
    """p2-r12: the branch's record names `pre`'s landing and the branch lacks it; once `pre`
    leaves `after`, dispatch takes the entry out (a local read only), keeps an entry with no
    label (`--requires`), and launches."""
    state, o, client, runner = world
    git(o.clone, "branch", BRANCH, "main")
    landing = _land(o, client)
    own = git(o.clone, "rev-parse", "main")  # the branch holds it: an unlabelled entry stays
    record(o.clone, BRANCH, [Landing(landing, "pre"), Landing(own, "")])
    text = (state / "judgements.yaml").read_text().replace("    after: [pre]\n", "", 1)
    (state / "judgements.yaml").write_text(text)
    code, out = _dispatch(state, "dep", "--yes")
    assert code == 0, out
    assert required(o.clone, BRANCH) == (Landing(own, ""),)
    assert continuing(o.clone, BRANCH) is None and len(runner.dispatched) == 1


def test_an_already_dispatched_batch_is_refused_before_any_proof(world: Any) -> None:
    """p2-r14: dispatching a live batch again is refused with the old words; no landing hold
    and no merge steps for a session's branch."""
    state, o, client, runner = world
    git(o.clone, "branch", BRANCH, "main")
    _events(state, CANCELLED[0])
    _land(o, client)
    code, out = _dispatch(state, "dep", "--yes")
    flat = _flat(out)
    assert code == 2, out
    assert "a batch is never started twice" in flat and "stale-start" not in flat
