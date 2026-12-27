"""`fr run fix-check` and the checker's return (spec 2026-12-batch-review-convergence R1 to
R5, R9, R10), on the phase review, the lens review and fr-debugging's review, each over a
session laid out from the captured resume (`tests/unit/review_flows.py`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.run import units
from fr.run.model import load_run_state

from tests.unit.review_flows import KINDS, Flow, commit, git, held

pytestmark = pytest.mark.own_artifacts

FIX = "src/fix.py"


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


def _reviewed_and_fixed(flow: Flow, files: dict[str, str | None] | None = None) -> tuple[str, str]:
    """The reviewer returned one `in` finding; the fix is committed. `(from, to)`: the
    commit the review was issued over and the fix."""
    flow.review()
    end = commit(flow.repo, files or {FIX: "fixed = True\n"})
    return _issued(flow), end


def _issued(flow: Flow) -> str:
    attempt = units.last_attempt(load_run_state(flow.repo, flow.run), flow.key)
    assert attempt is not None and attempt.ticket is not None
    return attempt.ticket.product_head


def _opened(flow: Flow, *fixes: str) -> str:
    out = flow.fix_check(*(fixes or (flow.first,)))
    assert out.exit_code == 0, out.output
    return str(out.output)


def _check(flow: Flow, start: str, end: str, line: str | None = None, **kw: str) -> None:
    flow.session.dispatch("checker-1", "general-purpose")
    flow.session.answer(
        "checker-1",
        flow.check_return(start, end, [line] if line else flow.obedient(start, end), **kw),
    )


def _fixed(flow: Flow) -> tuple[tuple[str, str, str], ...]:
    return ((flow.first, "in", "fixed"),)


def _evidence(flow: Flow) -> dict[str, str]:
    state = load_run_state(flow.repo, flow.run)
    owner = "implement" if flow.kind == "phase" else flow.step
    return units.evidence_of(state.steps[owner], flow.key)


# --- opening a round -----------------------------------------------------------------


def test_a_round_opens_for_a_returned_finding_and_prints_its_brief(flow: Flow) -> None:
    start, end = _reviewed_and_fixed(flow)
    before = flow.ticket()
    output = _opened(flow)
    assert "round 1 of 3" in output
    assert start in output and end in output
    assert "```fix-check" in output
    assert "Who counts" not in output or "fresh" in output
    assert flow.ticket()[1] != before[1]  # the revision moved, and fr printed the new one
    assert flow.ticket()[1] in output
    attempt = units.last_attempt(load_run_state(flow.repo, flow.run), flow.key)
    assert attempt is not None and attempt.ticket is not None
    assert attempt.ticket.pending_round is not None
    assert attempt.ticket.checked_head == attempt.ticket.product_head  # pending moves nothing


def test_the_same_commits_print_the_same_round_and_write_nothing(flow: Flow) -> None:
    _reviewed_and_fixed(flow)
    first = _opened(flow)
    cursor = flow.cursor_bytes()
    again = _opened(flow)
    assert flow.cursor_bytes() == cursor
    assert first.splitlines()[0] == again.splitlines()[0]


def test_newer_commits_with_no_answer_replace_the_round_uncounted(flow: Flow) -> None:
    start, _end = _reviewed_and_fixed(flow)
    _opened(flow)
    newer = commit(flow.repo, {FIX: "fixed = 2\n"})
    output = _opened(flow)
    assert "round 1 of 3" in output and newer in output and start in output
    ticket = units.last_attempt(load_run_state(flow.repo, flow.run), flow.key).ticket
    assert ticket is not None and not ticket.answered_rounds


@pytest.mark.parametrize(
    "why",
    ["uncommitted", "unknown-id", "stale-ticket", "stale-revision", "no-change", "moved-input"],
)
def test_a_round_is_refused_and_nothing_written(flow: Flow, why: str) -> None:
    if why == "no-change":
        flow.review()
    else:
        _reviewed_and_fixed(flow)
    kwargs: dict[str, str] = {}
    fixes = (flow.first,)
    if why == "uncommitted":
        (flow.repo / FIX).write_text("dirty = True\n")
    elif why == "unknown-id":
        fixes = (flow.first.replace("r1", "r9"),)
    elif why == "stale-ticket":
        kwargs["ticket"] = "0" * 64
    elif why == "stale-revision":
        kwargs["revision"] = "0" * 64
    elif why == "moved-input":
        _move_an_input(flow)
    cursor = flow.cursor_bytes()
    out = flow.fix_check(*fixes, **kwargs)
    assert out.exit_code == 2, out.output
    assert flow.cursor_bytes() == cursor
    said = " ".join(str(out.output).split())
    expected = {
        "uncommitted": "uncommitted code",
        "unknown-id": "returned by no reviewer or checker",
        "stale-ticket": "stale",
        "stale-revision": "stale",
        "no-change": "no code changed",
        "moved-input": "input",
    }[why]
    assert expected in said, said


def _move_an_input(flow: Flow) -> None:
    """Edit an input the review reads (the plan of the lens review, else its journal),
    outside its ticket."""
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now, journal_path

    if flow.kind == "lens":
        from tests.unit.lens_review_support import PLAN_REL

        prose = flow.repo / PLAN_REL / "_prose.md"
        prose.write_text(prose.read_text() + "\nmoved\n")
        git(flow.repo, "add", "-A")
        git(flow.repo, "commit", "-qm", "moved an input", "--no-verify")
        return
    if flow.kind == "debug":
        from fr.artifacts.layout import repo_rel

        path, slug, scope = flow.repo / repo_rel("journal-debug", "bug"), "bug", "debug"
    else:
        from tests.unit.lens_review_support import PLAN

        slug = PLAN if flow.kind == "lens" else "2026-05-09-fixture-minimal"
        path, scope = journal_path(flow.repo, "plan", slug), "plan"
    append_journal_entry(
        path,
        slug,
        JournalEntry(kind="discovery", scope=scope, id="moved", created=journal_now(), title="x"),  # type: ignore[arg-type]
    )
    git(flow.repo, "add", "-A")
    git(flow.repo, "commit", "-qm", "moved an input", "--no-verify")


def test_a_changed_contract_is_refused(flow: Flow) -> None:
    _reviewed_and_fixed(flow)
    shape = next(flow.shipped.rglob("*.yaml"))
    text = shape.read_text()
    edited = (
        text.replace("station: reviewer, kind: agent", "station: reviewer, kind: agent, tier: hard")
        if flow.kind == "debug"
        else text.replace("emits: [plan]", "emits: [plan]\n    tier: hard", 1)
    )
    assert edited != text
    shape.write_text(edited)
    cursor = flow.cursor_bytes()
    out = flow.fix_check(flow.first)
    assert out.exit_code == 2, out.output
    assert "contract" in " ".join(str(out.output).split())
    assert flow.cursor_bytes() == cursor


def test_a_review_with_no_ticket_has_nothing_to_check(tmp_path: Path, monkeypatch) -> None:
    flow = held("phase", tmp_path, monkeypatch)
    from fr.run.model import save_run_state
    from fr.run.tickets import replace

    state = load_run_state(flow.repo, flow.run)
    attempt = units.open_attempt(state.steps["implement"], flow.key)
    assert attempt is not None
    bare = replace(state, flow.key, attempt.model_copy(update={"ticket": None}))
    save_run_state(flow.repo, bare)
    flow.review()
    commit(flow.repo, {FIX: "x\n"})
    out = flow.cli(
        "run", "fix-check", "r1", *flow.where(), "--ticket", "x", "--revision", "y",
        "--fixes", flow.first,
    )  # fmt: skip
    assert out.exit_code == 2, out.output
    assert "nothing to check" in " ".join(str(out.output).split())


# --- the return ----------------------------------------------------------------------


def test_a_checked_fix_resolves_the_review_and_keeps_its_reviewers(flow: Flow) -> None:
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    _check(flow, start, end)
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 0, out.output
    evidence = _evidence(flow)
    assert evidence["fix_checks"] == f"1:checker-1:{start[:12]}..{end[:12]}"
    assert "reviewer-1" in evidence["reviewer"]
    attempt = units.last_attempt(load_run_state(flow.repo, flow.run), flow.key)
    assert attempt is not None and attempt.ticket is not None
    assert attempt.ticket.checked_head == end


def test_changed_code_with_no_round_names_both_ways(flow: Flow) -> None:
    _reviewed_and_fixed(flow)
    cursor = flow.cursor_bytes()
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 2, out.output
    said = " ".join(str(out.output).split())
    assert "fr run fix-check" in said and "abandon and reissue" in said
    assert flow.cursor_bytes() == cursor


RENAMED = {"src/app.py": None, "src/main.py": "app = 1\n"}


@pytest.mark.parametrize(
    ("case", "files", "line", "kw", "expected"),
    [
        ("missing-line", None, "", {}, "no line for"),
        ("given-to-nobody", {FIX: "x\n", "src/other.py": "y\n"}, None, {}, "given to no finding"),
        ("did-not-change", None, "{first} | fixed | src/fix.py, src/app.py", {}, "not change"),
        ("deleted-left-out", {FIX: "x\n", "src/app.py": None}, None, {}, "src/app.py"),
        ("renamed-left-out", RENAMED, "{first} | fixed | src/main.py", {}, "src/app.py"),
        ("unrelated-named", None, None, {"unrelated": "src/fix.py"}, "unrelated"),
        ("other-commits", None, None, {"other": "yes"}, "another commit"),
        ("malformed", None, "{first} | maybe | src/fix.py", {}, "is not `<finding> | fixed|open |"),
    ],
)  # fmt: skip
def test_a_return_that_does_not_cover_the_change_is_refused_and_writes_nothing(
    flow: Flow,
    case: str,
    files: dict[str, str | None] | None,
    line: str | None,
    kw: dict[str, str],
    expected: str,
) -> None:
    kw = dict(kw)  # the parameters are shared by the three reviews
    start, end = _reviewed_and_fixed(flow, files)
    _opened(flow)
    flow.session.dispatch("checker-1", "general-purpose")
    lines = [] if line == "" else [(line or f"{{first}} | fixed | {FIX}").format(first=flow.first)]
    if case == "renamed-left-out":
        lines = [f"{flow.first} | fixed | src/main.py"]
    if case == "deleted-left-out":
        lines = [f"{flow.first} | fixed | {FIX}"]
    head_from, head_to = (start[:7], "f" * 40) if kw.pop("other", None) else (start, end)
    flow.session.answer("checker-1", flow.check_return(head_from, head_to, lines, **kw))
    cursor = flow.cursor_bytes()
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 2, out.output
    assert expected in " ".join(str(out.output).split())
    assert flow.cursor_bytes() == cursor


def test_a_mode_only_change_left_out_is_refused(flow: Flow) -> None:
    flow.review()
    commit(flow.repo, {FIX: "x\n"})
    (flow.repo / "src" / "app.py").chmod(0o755)
    git(flow.repo, "add", "src/app.py")
    git(flow.repo, "commit", "-qm", "mode", "--no-verify")
    end = git(flow.repo, "rev-parse", "HEAD").strip()
    _opened(flow)
    _check(flow, _issued(flow), end, f"{flow.first} | fixed | {FIX}")
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 2, out.output
    assert "src/app.py" in " ".join(str(out.output).split())


def test_a_merge_from_main_voids_the_review(flow: Flow) -> None:
    flow.review()
    start = _issued(flow)
    branch = git(flow.repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    git(flow.repo, "checkout", "-q", "-b", "side", start)
    commit(flow.repo, {"src/side.py": "side\n"}, "side")
    git(flow.repo, "checkout", "-q", branch)
    commit(flow.repo, {FIX: "x\n"})
    git(flow.repo, "merge", "-q", "--no-ff", "-m", "merge", "side")
    end = git(flow.repo, "rev-parse", "HEAD").strip()
    _opened(flow)
    _check(flow, start, end, f"{flow.first} | fixed | {FIX}, src/side.py")
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 2, out.output
    assert "merge" in " ".join(str(out.output).split())


def test_a_commit_after_the_round_is_refused(flow: Flow) -> None:
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    _check(flow, start, end)
    commit(flow.repo, {FIX: "later\n"})
    cursor = flow.cursor_bytes()
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 2, out.output
    assert "fr run fix-check" in " ".join(str(out.output).split())
    assert flow.cursor_bytes() == cursor


def test_no_block_at_all_while_the_record_claims_a_fix_is_refused(flow: Flow) -> None:
    _reviewed_and_fixed(flow)
    _opened(flow)
    cursor = flow.cursor_bytes()
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 2, out.output
    assert "no answer yet" in " ".join(str(out.output).split())
    assert flow.cursor_bytes() == cursor


def test_two_checkers_that_differ_are_refused(flow: Flow) -> None:
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    _check(flow, start, end)
    flow.session.dispatch("checker-2", "general-purpose")
    flow.session.answer(
        "checker-2", flow.check_return(start, end, [f"{flow.first} | open | {FIX}"])
    )
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 2, out.output
    assert "two checkers differ" in " ".join(str(out.output).split())


def test_a_finding_recorded_fixed_that_the_checker_left_open_is_refused(flow: Flow) -> None:
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    _check(flow, start, end, f"{flow.first} | open | {FIX}")
    cursor = flow.cursor_bytes()
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 2, out.output
    assert "last answer says open" in " ".join(str(out.output).split())
    assert flow.cursor_bytes() == cursor


def test_a_new_in_finding_left_open_is_refused(flow: Flow) -> None:
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    new = flow.first.replace("r1", "r2")
    _check(flow, start, end, new=f"{new} | in | still wrong")
    out = flow.resolve(findings=(*_fixed(flow), (new, "in", "open")))
    assert out.exit_code == 2, out.output
    assert new in " ".join(str(out.output).split())


def test_uncommitted_files_never_enter_the_comparison_of_two_commits(flow: Flow) -> None:
    """A stray file is no changed path of the round: the return is judged on the two
    commits alone; a resolve that refuses uncommitted files today still does."""
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    _check(flow, start, end)
    (flow.repo / "src" / "stray.py").write_text("stray\n")
    out = flow.resolve(findings=_fixed(flow))
    said = " ".join(str(out.output).split())
    assert "given to no finding" not in said and "fix check" not in said, said
    if flow.kind == "debug":  # a schema-2 return refuses an unclean checkout, as before
        assert out.exit_code == 2, said
    else:
        assert out.exit_code == 0, said


def test_a_new_finding_recorded_fixed_without_a_check_of_its_own_is_refused(flow: Flow) -> None:
    """R5: the record never says that a finding is fixed; only a further round does."""
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    new = flow.first.replace("r1", "r2")
    _check(flow, start, end, new=f"{new} | in | still wrong")
    cursor = flow.cursor_bytes()
    out = flow.resolve(findings=(*_fixed(flow), (new, "in", "fixed")))
    assert out.exit_code == 2, out.output
    assert f"{new} recorded fixed, but no fix check" in " ".join(str(out.output).split())
    assert flow.cursor_bytes() == cursor


def test_a_voided_round_is_not_replaced_by_the_next_one(flow: Flow) -> None:
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    _check(flow, start, end, f"{flow.first} | fixed | ", unrelated=FIX)
    commit(flow.repo, {FIX: "fixed = 2\n"})
    cursor = flow.cursor_bytes()
    out = flow.fix_check(flow.first)
    assert out.exit_code == 2, out.output
    assert "voids the review" in " ".join(str(out.output).split())
    assert flow.cursor_bytes() == cursor


def test_a_lens_the_fix_makes_necessary_is_still_owed(tmp_path: Path, monkeypatch) -> None:
    """R9: the set is computed again at the resolve, over the checked fix."""
    rule = f"require:\n  - paths: ['{FIX}']\n    lenses: [security]\n"
    flow = held("lens", tmp_path, monkeypatch, lens_config=rule)
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    _check(flow, start, end)
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 2, out.output
    assert "security" in " ".join(str(out.output).split())


@pytest.mark.parametrize("kind", ["phase", "debug"])
def test_a_review_held_across_the_upgrade_checks_a_fix_and_resolves(
    kind, tmp_path: Path, monkeypatch
) -> None:
    """R18: version 14 held it, fr migrates the stamp alone, and the seal still verifies."""
    from fr.artifacts import run_migrations
    from fr.run import units
    from fr.run.model import load_run_state, run_path, save_run_state
    from fr.run.tickets import sealed

    flow = held(kind, tmp_path, monkeypatch)
    state = load_run_state(flow.repo, flow.run)
    attempt = units.last_attempt(state, flow.key)
    assert attempt is not None and attempt.ticket is not None
    older = attempt.ticket.model_copy(update={"journaled": None})  # version 14 kept none
    save_run_state(flow.repo, sealed(state, flow.key, attempt, older))
    cursor = run_path(flow.repo, flow.run)
    now = cursor.read_text()
    cursor.write_text(now.replace("schema_version: 15", "schema_version: 14", 1))
    git(flow.repo, "commit", "-qam", "held by an older fr", "--no-verify")
    assert run_migrations(flow.repo, dry_run=False).failed == ()
    assert cursor.read_text() == now
    git(flow.repo, "commit", "-qam", "migrated", "--no-verify")
    start, end = _reviewed_and_fixed(flow)
    _opened(flow)
    _check(flow, start, end)
    out = flow.resolve(findings=_fixed(flow))
    assert out.exit_code == 0, out.output
