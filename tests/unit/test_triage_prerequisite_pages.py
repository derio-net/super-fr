"""What the pages show of a held dependent (spec 2026-12-batch-prerequisite-ancestry R12).

`read_board` proves through its own clients and clones, with no fetch and no write, and
`BoardReads` carries the answers: the Kanban card's hint and `next_up` name the prerequisite,
its landing, what was found and the recovery. With no reads, or a repository it has no clone of,
a batch with prerequisites reads as not checked, and is never next. Text from the forge or git
is cleaned. Throwaway repositories and a fake forge only.
"""

from __future__ import annotations

import html
import json
import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import triage_cmd, triage_kanban_cmd
from fr.gh import GhError
from fr.ghclient import UnsupportedForgeOperation
from fr.triage.approval import DriverVerdicts
from fr.triage.board_reads import read_board
from fr.triage.gitseam import Checkout
from fr.triage.kanban import build_board
from fr.triage.model import Judgements, Scope
from fr.triage.prerequisites import NOT_CHECKED
from fr.triage.views import next_up
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient
from tests.unit.test_triage_prerequisite_pass import REPO, _world
from tests.unit.test_triage_prerequisites import Origin, git, origin
from tests.unit.test_triage_prerequisites import _hermetic as _hermetic  # an autouse fixture


def _client(landing: str) -> FakeGhClient:
    client = FakeGhClient()
    client.add_pr(REPO, 10, state="MERGED", merge_commit=landing, head_ref="feat/batch-pre")
    return client


def _state(o: Origin) -> tuple[str, str]:
    """Every ref and the configuration of the clone: what a read must leave as it was."""
    refs = git(o.clone, "for-each-ref", "--format=%(refname) %(objectname)")
    return refs, git(o.clone, "config", "--local", "--list")


def _reads(o: Origin, client: Any, judgements: Judgements, facts: Any) -> Any:
    return read_board(facts, judgements, lambda repo: client, lambda repo: o.clone)


def _card(board: Any, bid: str) -> Any:
    return next(c for col in board.columns for c in col.cards if c.batch.id == bid)


def test_read_board_proves_with_no_fetch_and_no_write(tmp_path: Path) -> None:
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")  # on origin; the clone has not fetched it
    facts, judgements = _world()
    before = _state(o)
    reads = _reads(o, _client(landing), judgements, facts)
    assert _state(o) == before
    hold = reads.proofs["dep"].hold
    assert hold is not None and hold.kind == "not-landed" and hold.prerequisite == "pre"
    assert landing in hold.expected and hold.found == "it is not in the clone"
    git(o.clone, "fetch", "-q", "origin")  # the driver's fetch, not the board's
    assert _reads(o, _client(landing), judgements, facts).proofs["dep"].hold is None


def test_next_up_and_the_card_name_the_hold_and_its_recovery(tmp_path: Path) -> None:
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    facts, judgements = _world()
    reads = _reads(o, _client(landing), judgements, facts)
    [row] = [r for r in next_up(facts, judgements, reads=reads) if r.ref == "dep"]
    assert row.waiting
    assert row.reason.startswith("prerequisite pre is not proven (not-landed): expected")
    assert landing in row.reason and "To recover: the next pass checks again" in row.reason
    card = _card(build_board(facts, judgements, {}, reads=reads), "dep")
    assert card.hint == f"held: {row.reason}"


def test_with_no_reads_or_no_clone_it_is_not_checked_and_never_next(tmp_path: Path) -> None:
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    facts, judgements = _world()
    [row] = [r for r in next_up(facts, judgements) if r.ref == "dep"]
    assert (row.reason, row.waiting) == (NOT_CHECKED, True)
    reads = read_board(facts, judgements, lambda repo: _client(landing), lambda repo: None)
    assert "dep" not in reads.proofs
    [row] = [r for r in next_up(facts, judgements, reads=reads) if r.ref == "dep"]
    assert row.reason == NOT_CHECKED
    assert _card(build_board(facts, judgements, {}, reads=reads), "dep").hint == (
        f"held: {NOT_CHECKED}"
    )
    proven = _reads(o, _client(landing), judgements, facts)
    assert "dep" in {r.ref for r in next_up(facts, judgements, reads=proven) if not r.waiting}


@pytest.mark.parametrize("passed", [False, True])
def test_owed_typed_obligations_hold_the_pages(tmp_path: Path, passed: bool) -> None:
    """l-tests-r3: the pages read the prerequisite's typed obligations as the driver does:
    owed, the dependent waits with why; passed at the PR's head, it is next."""
    from tests.unit.test_triage_prerequisite_dispatch import HEAD, typed

    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    facts, judgements = _world()
    facts = facts.model_copy(update={"prs": [facts.prs[0].model_copy(update={"head_oid": ""})]})
    client = _client(landing)
    client.prs[(REPO, 10)]["head_oid"] = HEAD
    typed(client, 10, passed=passed, repo=REPO)
    reads = _reads(o, client, judgements, facts)
    [row] = [r for r in next_up(facts, judgements, reads=reads) if r.ref == "dep"]
    assert row.waiting is not passed, row
    assert passed or "its post-merge ops are owed: ops-post@prod (r1) not passed" in row.reason


def test_forge_and_git_text_is_cleaned(tmp_path: Path) -> None:
    o = origin(tmp_path)
    facts, judgements = _world()

    class Hostile(FakeGhClient):
        def pr_view(self, repo: str, number: int) -> dict[str, Any]:
            raise GhError("HTTP 502 \x1b[31mred\u202e")

    reads = _reads(o, Hostile(), judgements, facts)
    hold = reads.proofs["dep"].hold
    assert hold is not None and hold.kind == "landing-unread"
    assert "\x1b" not in hold.found and "\u202e" not in hold.found
    assert "\\x1b" in hold.found and "\\u202e" in hold.found
    assert (
        subprocess.run(
            ["git", "-C", str(o.clone), "status", "--porcelain"], capture_output=True, text=True
        ).stdout
        == ""
    )


# ------------------------------------------------------------ reads per render (Phase 2 review)


def _views(client: FakeGhClient) -> int:
    return sum(1 for name, _ in client.calls if name == "pr_view")


def test_one_merged_pr_is_viewed_once_per_render(tmp_path: Path) -> None:
    """p2b-r5: three dependents of one merged prerequisite cost one view; the driver's kept
    answer costs none; `queue list`'s read asks no proof at all."""
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    more = [{"id": f"dep{i}", "title": "d", "ids": [f"demo#{i}"], "after": ["pre"], "wave": 1}
            for i in (4, 5)]  # fmt: skip
    facts, judgements = _world(*more)
    client = _client(landing)
    reads = _reads(o, client, judgements, facts)
    assert {"dep", "dep4", "dep5"} <= set(reads.proofs) and _views(client) == 1
    told = DriverVerdicts()
    told.landings[REPO, 10] = client.pr_view(REPO, 10)
    kept = _client(landing)
    reads = read_board(facts, judgements, lambda r: kept, lambda r: o.clone, told=told)
    assert reads.proofs["dep"].hold is None and _views(kept) == 0
    quiet = _client(landing)
    reads = read_board(facts, judgements, lambda r: quiet, lambda r: o.clone, proofs=False)
    assert reads.proofs == {} and _views(quiet) == 0


def test_a_waived_left_scope_prerequisite_needs_no_clone(tmp_path: Path) -> None:
    """p2b-r6: `w` waits for `pre` and for `gone`, which left the scope and is waived: the
    page proves it as the driver does, from `pre` alone."""
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    waiver = {"prerequisite": "gone", "stage": "left-scope", "reason": "moved",
              "at": "2026-12-30T10:00:00Z"}  # fmt: skip
    facts, judgements = _world(
        {"id": "gone", "title": "gone", "ids": ["moved#9"]},
        {"id": "w", "title": "w", "ids": ["demo#4"], "after": ["pre", "gone"], "wave": 1,
         "waivers": [waiver]},
    )  # fmt: skip
    facts = facts.model_copy(update={"issues": [i for i in facts.issues if i.number != 9]})
    proof = _reads(o, _client(landing), judgements, facts).proofs["w"]
    assert proof.hold is None and proof.waived == ("gone",)


# --------------------------------------------- forges that cannot answer (Phase 2 check p2-r1)


def _landed(tmp_path: Path) -> tuple[Origin, str]:
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    return o, landing


def test_a_forge_that_cannot_list_comments_holds_the_dependent_and_says_how_out(
    tmp_path: Path,
) -> None:
    """p2-r1: GitLab and Gitea cannot list a PR's comments, so the typed obligations are never
    read: the dependent waits, as the driver's own read has it, and the page says so plainly,
    with the one way out that works (a waiver does not lift it). The page never raises."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    client = _client(landing)

    def unsupported(repo: str, number: int) -> Any:
        raise UnsupportedForgeOperation("list_issue_comments", "gitea")

    client.list_issue_comments = unsupported  # type: ignore[method-assign]
    proof = _reads(o, client, judgements, facts).proofs["dep"]
    assert proof.gate is not None and proof.gate[0] == "waiting"
    text = proof.reason or ""
    assert "cannot list a PR's comments" in text and "fr triage batch edit dep --no-after" in text
    assert "fr triage batch waive" not in text


def test_a_forge_whose_pr_view_is_unsupported_is_an_unread_landing(tmp_path: Path) -> None:
    """p2-r1: the merged PR's view raising `UnsupportedForgeOperation` is a hold, never a
    raise out of the page."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    client = _client(landing)

    def unsupported(repo: str, number: int) -> Any:
        raise UnsupportedForgeOperation("pr_view", "gitea")

    client.pr_view = unsupported  # type: ignore[method-assign]
    hold = _reads(o, client, judgements, facts).proofs["dep"].hold
    assert hold is not None and hold.kind == "landing-unread" and "gitea" in hold.found


def test_a_forge_client_that_cannot_be_built_is_an_unread_answer(tmp_path: Path) -> None:
    """p2-r1: whatever building the repository's client raises, the page holds the dependent
    and is written."""
    o, _ = _landed(tmp_path)
    facts, judgements = _world()

    def no_client(repo: str) -> Any:
        raise ValueError("no forge adapter for this host")

    proof = read_board(facts, judgements, no_client, lambda repo: o.clone).proofs["dep"]
    assert proof.reason is not None and proof.gate is not None


def test_the_driver_pages_reuse_the_obligations_the_pass_read(tmp_path: Path) -> None:
    """p2-r5: with the pass's answer for `pre` kept, a render lists no comments of its PR."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    client = _client(landing)
    told = DriverVerdicts()
    told.obligations["pre"] = ""
    proof = read_board(facts, judgements, lambda r: client, lambda r: o.clone, told=told)
    assert proof.proofs["dep"].reason is None
    assert [n for n, _ in client.calls if n == "list_issue_comments"] == []


# ------------------------------------------------------ the reissued review (p2-r8 to p2-r17)


def _no_comments(client: FakeGhClient) -> None:
    def gitea(repo: str, number: int) -> Any:
        raise UnsupportedForgeOperation("list_issue_comments", "gitea")

    client.list_issue_comments = gitea  # type: ignore[method-assign]


def test_the_card_of_a_dependent_the_gate_holds_waits_with_the_reason(tmp_path: Path) -> None:
    """p2-r8: the Batches card of a dependent whose prerequisite's typed obligations are
    unread is in the waiting column and says why and the way out, never "queued"."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    client = _client(landing)
    _no_comments(client)
    reads = _reads(o, client, judgements, facts)
    board = build_board(facts, judgements, {}, reads=reads)
    card = _card(board, "dep")
    [column] = [col for col in board.columns if card in col.cards]
    assert column.key == "waiting"
    assert "cannot list a PR's comments" in card.hint and "fr triage batch edit dep" in card.hint


@pytest.mark.parametrize("call", ["pr_view", "list_issue_comments"])
def test_a_forge_answer_that_is_not_json_is_unread_and_the_page_is_written(
    tmp_path: Path, call: str
) -> None:
    """p2-r11: any failure of the two forge reads is that batch's unread answer."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    client = _client(landing)

    def garbled(repo: str, number: int) -> Any:
        return json.loads("<html>a proxy's error page</html>")

    setattr(client, call, garbled)
    proof = _reads(o, client, judgements, facts).proofs["dep"]
    assert proof.reason is not None


def test_the_pages_print_commands_with_their_own_scope_arguments(tmp_path: Path) -> None:
    """p2-r15: the page's own `--dir` is on every command its proofs and its gate print."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    client = _client(landing)
    _no_comments(client)
    args = ("--repo", REPO, "--dir", str(tmp_path / "state"))
    reads = read_board(facts, judgements, lambda r: client, lambda r: o.clone, scope_args=args)
    [row] = [r for r in next_up(facts, judgements, reads=reads) if r.ref == "dep"]
    assert f"fr triage batch edit dep --no-after {shlex.join(args)}" in row.reason


def test_with_origin_head_unset_the_page_contacts_no_origin_and_writes_nothing(
    tmp_path: Path,
) -> None:
    """p2-r16: no `origin/HEAD`: the page names no default branch, runs no `set-head`, and the
    dependent reads as not checked here."""
    o, landing = _landed(tmp_path)
    git(o.clone, "remote", "set-head", "origin", "--delete")
    facts, judgements = _world()
    before = _state(o)
    reads = _reads(o, _client(landing), judgements, facts)
    assert _state(o) == before and "dep" not in reads.proofs
    [row] = [r for r in next_up(facts, judgements, reads=reads) if r.ref == "dep"]
    assert row.reason == NOT_CHECKED


def test_a_failed_merged_pr_read_is_asked_once_per_render(tmp_path: Path) -> None:
    """p2-r17: four dependents of one PR whose view fails: one view in the render."""
    o, landing = _landed(tmp_path)
    more = [{"id": f"dep{i}", "title": "d", "ids": [f"demo#{i}"], "after": ["pre"], "wave": 1}
            for i in (4, 5, 7)]  # fmt: skip
    facts, judgements = _world(*more)
    client = _client(landing)
    calls: list[int] = []

    def missing(repo: str, number: int) -> Any:
        calls.append(number)
        raise GhError("HTTP 404: Not Found")

    client.pr_view = missing  # type: ignore[method-assign]
    reads = _reads(o, client, judgements, facts)
    assert all(reads.proofs[d].hold is not None for d in ("dep", "dep4", "dep5", "dep7"))
    assert calls == [10]


# --------------------------------------------------------- the last check (p2-r21 to p2-r23)


def test_the_waiting_card_of_an_owed_ops_post_label_gives_the_gates_reason(
    tmp_path: Path,
) -> None:
    """l-docs-accuracy-r4, R12: an unpassed `gate:ops-post` on the prerequisite's PR puts the
    card in the waiting column by its labels; its hint is the gate's reason, as Next up's."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    facts = facts.model_copy(
        update={"prs": [facts.prs[0].model_copy(update={"labels": ["gate:ops-post"]})]}
    )
    reads = _reads(o, _client(landing), judgements, facts)
    board = build_board(facts, judgements, {}, reads=reads)
    card = _card(board, "dep")
    [column] = [col for col in board.columns if card in col.cards]
    [row] = [r for r in next_up(facts, judgements, reads=reads) if r.ref == "dep"]
    owed = "its post-merge ops are owed: gate:ops-post not passed"
    assert column.key == "waiting" and owed in row.reason, row
    assert card.hint == row.reason


def test_the_gated_card_waits_for_its_prerequisite_not_the_queue(tmp_path: Path) -> None:
    """p2-r22: the card of a dependent the gate holds names the dependency as its party, and
    shows that prerequisite as not yet met, as its hint does."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    client = _client(landing)
    _no_comments(client)
    card = _card(build_board(facts, judgements, {}, reads=_reads(o, client, judgements, facts)),
                 "dep")  # fmt: skip
    assert card.wait.party == "dependency"
    assert [(d.batch_id, d.state) for d in card.after] == [("pre", "waiting")]


def test_a_clone_that_cannot_be_entered_reads_as_not_checked(tmp_path: Path) -> None:
    """p2-r21: the page cannot read the clone's default branch: the batch is not checked here,
    and the page is written."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    o.clone.chmod(0)
    try:
        reads = _reads(o, _client(landing), judgements, facts)
    finally:
        o.clone.chmod(0o755)
    assert "dep" not in reads.proofs


def _state_dir(tmp_path: Path, facts: Any, judgements: Any) -> Path:
    state = tmp_path / "state"
    state.mkdir()
    (state / "facts.json").write_text(json.dumps(facts.to_json()), encoding="utf-8")
    data = judgements.model_dump(mode="json", by_alias=True, exclude_defaults=True)
    (state / "judgements.yaml").write_text(json.dumps({**data, "schema": 21}), "utf-8")
    return state


@pytest.fixture
def page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Origin, Any]:
    """A state whose `dep` waits for typed obligations no forge can list, read live through
    a real clone: every page prints `batch edit dep --no-after` with its own options."""
    o, landing = _landed(tmp_path)
    facts, judgements = _world()
    client = _client(landing)
    _no_comments(client)
    monkeypatch.setattr(triage_kanban_cmd, "read_board", read_board)  # conftest reads none
    monkeypatch.setattr(triage_kanban_cmd, "make_client", lambda url: client)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return _state_dir(tmp_path, facts, judgements), o, client


def _printed(path: Path) -> str:
    return " ".join(html.unescape(path.read_text(encoding="utf-8")).split())


def test_the_batches_page_prints_the_edit_with_its_own_options(page: Any) -> None:
    state, o, _ = page
    args = ["--repo", REPO, "--dir", str(state)]
    out, _, _ = triage_kanban_cmd.write_board(
        Scope(kind="repo", target=REPO), state, scope_args=args, checkouts={REPO: o.clone}
    )
    assert f"fr triage batch edit dep --no-after {shlex.join(args)}" in _printed(out)


def test_the_overview_page_prints_the_edit_with_its_own_options(page: Any) -> None:
    state, o, _ = page
    args = ["--repo", REPO, "--dir", str(state)]
    written = triage_cmd.write_overview(
        Scope(kind="repo", target=REPO), state, now=datetime.now(UTC),
        checkouts={REPO: o.clone}, scope_args=args,
    )  # fmt: skip
    assert f"fr triage batch edit dep --no-after {shlex.join(args)}" in _printed(written.path)


def test_the_overview_command_prints_the_edit_with_its_own_options(
    page: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, o, _ = page
    monkeypatch.chdir(o.clone)  # the clone it runs in is the repo's
    monkeypatch.setattr(Checkout, "origin_repo", lambda self: REPO)
    result = CliRunner().invoke(app, ["triage", "overview", "--repo", REPO, "--dir", str(state)])
    assert result.exit_code == 0, result.output
    args = ["--repo", REPO, "--dir", str(state.resolve())]
    assert f"fr triage batch edit dep --no-after {shlex.join(args)}" in _printed(
        state / "overview.html"
    )


# ------------------------------------------- a card the page could not check (p2-r24)

OWED = "its post-merge ops are owed: gate:ops-post not passed"


@pytest.mark.parametrize("clone", ["none", "no-origin-head"])
def test_the_card_and_next_up_agree_on_a_batch_the_page_could_not_check(
    tmp_path: Path, clone: str
) -> None:
    """p2-r24: the driver's answer says `pre` owes its ops; the page has no clone of the repo,
    or one with no `origin/HEAD`. The card waits for `pre`, with the reason `next_up` gives,
    never "queued"."""
    o, landing = _landed(tmp_path)
    if clone == "no-origin-head":
        git(o.clone, "remote", "set-head", "origin", "--delete")
    facts, judgements = _world()
    told = DriverVerdicts()
    told.obligations["pre"] = OWED
    path = None if clone == "none" else o.clone
    reads = read_board(facts, judgements, lambda r: _client(landing), lambda r: path, told=told)
    assert "dep" not in reads.proofs
    [row] = [r for r in next_up(facts, judgements, reads=reads) if r.ref == "dep"]
    board = build_board(facts, judgements, {}, reads=reads)
    card = _card(board, "dep")
    [column] = [col for col in board.columns if card in col.cards]
    assert OWED in row.reason and card.hint == row.reason
    assert column.key == "waiting" and card.wait.party == "dependency"
    assert [(d.batch_id, d.state) for d in card.after] == [("pre", "waiting")]
