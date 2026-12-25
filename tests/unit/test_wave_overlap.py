"""`fr.triage.wave_overlap`: which open batches of one wave expect to change the same
files (spec 2026-11-24-wave-queue-gaps R7-R10). Pure over fixture facts."""

from __future__ import annotations

from typing import Any

import pytest
from fr.triage.batch import cited_paths, suggest
from fr.triage.model import Batch, Facts, Issue, Judgements, PullRequest, TriageConfig
from fr.triage.path_match import Expected, Unread
from fr.triage.wave_overlap import (
    Overlap,
    expected_paths,
    overlap_brief_lines,
    overlap_line,
    overlap_lines,
    wave_overlaps,
)

REPO = "derio-net/super-fr"


def _issue(number: int, **kw: Any) -> Issue:
    return Issue(
        repo=REPO,
        number=number,
        title=f"issue {number}",
        state=kw.pop("state", "open"),
        url=f"https://github.com/{REPO}/issues/{number}",
        author_association=kw.pop("author_association", "OWNER"),
        **kw,
    )


def _facts(*issues: Issue, prs: list[PullRequest] | None = None, config: Any = None) -> Facts:
    return Facts(
        viewer="operator",
        schema=3,
        scope="derio-net--super-fr",
        kind="repo",
        collected_at="2026-11-25T12:00:00+00:00",
        repos=[REPO],
        issues=list(issues),
        prs=prs or [],
        config={REPO: TriageConfig.model_validate(config)} if config is not None else {},
    )


def _judged(**details: str) -> Judgements:
    issues = {f"super-fr#{n}": {"tier": 1, "detail": d} for n, d in details.items()}
    return Judgements.model_validate(
        {
            "schema": 14,
            "ranked_at": "2026-11-25",
            "tiers": [{"n": 1, "title": "Now"}],
            "issues": issues,
        }
    )


def _batch(bid: str, *numbers: int, wave: int | None = 1, dispatched: bool = False) -> Batch:
    doc: dict[str, Any] = {
        "id": bid,
        "title": bid,
        "ids": [f"super-fr#{n}" for n in numbers],
        "wave": wave,
    }
    if dispatched:  # a PR is the batch's only once the batch was dispatched
        doc["events"] = [
            {
                "kind": "dispatch",
                "at": "2026-11-24T10:00:00Z",
                "runner": "herdr",
                "handle": "w:p",
                "branch": f"feat/batch-{bid}",
            }
        ]
    return Batch.model_validate(doc)


def _pr(batch_id: str, files: list[str]) -> PullRequest:
    return PullRequest(
        repo=REPO,
        number=900,
        title="t",
        state="OPEN",
        is_draft=True,
        created_at="2026-11-25T00:00:00+00:00",
        url="https://x/pr",
        head_ref=f"feat/batch-{batch_id}",
        author="operator",
        cross_repo=False,
        files=files,
    )


def test_cited_paths_of_the_members_details_are_the_expected_paths() -> None:
    j = _judged(**{"1": "touches `packages/fr/src/fr/a.py` and b/c.py"})
    got = expected_paths(_batch("x", 1), j, _facts(_issue(1)))
    assert got.paths == {"packages/fr/src/fr/a.py", "b/c.py"}
    assert got.source == "cited"


def test_a_trusted_issue_body_is_read_and_an_untrusted_one_is_skipped() -> None:
    j = _judged(**{"1": "nothing", "2": "nothing"})
    facts = _facts(
        _issue(1, body="see docs/x.md"),
        _issue(2, body="see docs/evil.md", author="eve", author_association="NONE"),
    )
    assert expected_paths(_batch("x", 1, 2), j, facts).paths == {"docs/x.md"}


def test_the_prs_changed_files_replace_the_citations_when_a_pr_exists() -> None:
    j = _judged(**{"1": "cites old/path.py"})
    facts = _facts(_issue(1), prs=[_pr("x", ["new/file.py"])])
    got = expected_paths(_batch("x", 1, dispatched=True), j, facts)
    assert (got.paths, got.source) == ({"new/file.py"}, "pr")


def test_generated_and_version_files_are_left_out() -> None:
    cfg = {
        "generated": ["docs/reference/*.md", "mirrors/**"],
        "version": {
            "source": {"file": "pyproject.toml", "key": "project.version"},
            "files": ["pyproject.toml", "uv.lock"],
            "set": "x {version}",
        },
    }
    j = _judged(**{"1": "a/real.py docs/reference/cli.md mirrors/skills/x.md uv.lock"})
    assert expected_paths(_batch("x", 1), j, _facts(_issue(1), config=cfg)).paths == {"a/real.py"}
    pr_facts = _facts(
        _issue(1),
        config=cfg,
        prs=[_pr("x", ["a/real.py", "docs/reference/cli.md", "pyproject.toml"])],
    )
    assert expected_paths(_batch("x", 1, dispatched=True), j, pr_facts).paths == {"a/real.py"}


def _two(
    a_text: str, b_text: str, *, wa: int | None = 1, wb: int | None = 1
) -> tuple[list[Batch], Judgements, Facts]:
    j = _judged(**{"1": a_text, "2": b_text})
    return [_batch("a", 1, wave=wa), _batch("b", 2, wave=wb)], j, _facts(_issue(1), _issue(2))


def test_two_open_batches_of_one_wave_sharing_a_path_overlap_by_suffix() -> None:
    batches, j, f = _two("tests/x.py", "x.py")
    (o,) = wave_overlaps(batches, j, f)
    assert (o.wave, o.a, o.b) == (1, "a", "b")
    assert o.paths == ("tests/x.py",)  # the longer spelling names the file


def test_no_overlap_across_waves_or_without_a_wave_or_without_a_shared_path() -> None:
    assert wave_overlaps(*_two("a/x.py", "a/x.py", wb=2)) == []
    assert wave_overlaps(*_two("a/x.py", "a/x.py", wa=None, wb=None)) == []
    assert wave_overlaps(*_two("a/x.py", "a/y.py")) == []


def test_a_closed_batch_overlaps_nothing() -> None:
    batches, j, f = _two("a/x.py", "a/x.py")
    f = f.model_copy(update={"issues": [_issue(1, state="closed"), _issue(2, state="closed")]})
    assert wave_overlaps(batches, j, f) == []


def test_only_keeps_the_pairs_that_batch_forms() -> None:
    j = _judged(**{"1": "p/x.py", "2": "p/x.py", "3": "q/y.py", "4": "q/y.py"})
    batches = [_batch("a", 1), _batch("b", 2), _batch("c", 3), _batch("d", 4)]
    f = _facts(*(_issue(n) for n in (1, 2, 3, 4)))
    assert [(o.a, o.b) for o in wave_overlaps(batches, j, f)] == [("a", "b"), ("c", "d")]
    assert [(o.a, o.b) for o in wave_overlaps(batches, j, f, only="d")] == [("c", "d")]


def test_the_line_names_wave_batches_paths_and_both_remedies() -> None:
    line = overlap_line(Overlap(2, "a", "b", ("p/x.py", "q/y.py")), 3)
    for needle in ("wave 2", "`a`", "`b`", "p/x.py", "q/y.py", "one batch", "wave 3"):
        assert needle in line


def test_overlap_lines_is_the_helper_the_verbs_print_from() -> None:
    batches, j, f = _two("p/x.py", "p/x.py")
    (line,) = overlap_lines(batches, j, f)
    assert line == overlap_line(wave_overlaps(batches, j, f)[0], 2)
    assert overlap_lines(batches, j, f, only="zzz") == []


def test_the_brief_lines_name_the_other_batch_the_paths_and_the_handback() -> None:
    batches, j, f = _two("p/x.py", "p/x.py")
    text = " ".join(overlap_brief_lines(batches[0], batches, j, f)).lower()
    assert "`b`" in text and "p/x.py" in text
    assert "whichever" in text and "lands second" in text and "conflict hand-back" in text
    assert overlap_brief_lines(_batch("c", 3), batches, j, f) == []


def test_batches_of_different_repos_never_overlap_though_they_cite_one_path() -> None:
    other = "derio-net/other"
    j = _judged(**{"1": "touches a/same.py"})
    j.issues["other#9"] = j.issues["super-fr#1"]
    facts = _facts(
        _issue(1),
        Issue(
            repo=other,
            number=9,
            title="t",
            state="open",
            url=f"https://github.com/{other}/issues/9",
            author_association="OWNER",
        ),
    )
    facts.repos.append(other)
    a, b = (
        _batch("a", 1),
        Batch.model_validate({"id": "b", "title": "b", "ids": ["other#9"], "wave": 1}),
    )
    assert wave_overlaps([a, b], j, facts) == []
    assert wave_overlaps([a, _batch("c", 1)], j, facts) != []


def test_repo_names_differing_only_in_case_still_overlap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # R11: the comparison itself is case-blind, whatever spelling reaches it (a batch
    # built without the loader's lowercasing keeps its case)
    import fr.triage.wave_overlap as wo

    monkeypatch.setattr(wo, "is_open", lambda b, facts: True)
    monkeypatch.setattr(
        wo, "expected_paths", lambda b, j, f, p=None: Expected(frozenset({"a/same.py"}), "cited")
    )
    a = _batch("a", 1).model_copy(update={"ids": ["Super-FR#1"]})
    b = _batch("b", 2)
    assert a.repo_name != b.repo_name
    (o,) = wave_overlaps([a, b], _judged(), _facts())
    assert o.paths == ("a/same.py",)


def test_batches_of_one_repo_spelled_in_two_cases_are_compared() -> None:
    # `Batch` lowercases member ids on load, so the spellings meet as one repo name
    j = _judged(**{"1": "touches a/same.py", "2": "touches a/same.py"})
    a = Batch.model_validate({"id": "a", "title": "a", "ids": ["Super-FR#1"], "wave": 1})
    b = _batch("b", 2)
    assert a.repo_name == b.repo_name
    (o,) = wave_overlaps([a, b], j, _facts(_issue(1), _issue(2)))
    assert o.paths == ("a/same.py",)


def test_a_plan_with_no_pr_is_the_expected_set_minus_generated_and_version_files() -> None:
    cfg = {
        "generated": ["mirrors/**"],
        "version": {
            "source": {"file": "pyproject.toml", "key": "project.version"},
            "files": ["uv.lock"],
            "set": "x {version}",
        },
    }
    j = _judged(**{"1": "cites old/path.py"})
    facts = _facts(_issue(1), config=cfg)
    plan = frozenset({"a/real.py", "mirrors/x.md", "uv.lock"})
    got = expected_paths(_batch("x", 1), j, facts, plan=plan)
    assert got == Expected(frozenset({"a/real.py"}), "plan")


@pytest.mark.parametrize("plan", [None, Unread("unreadable"), frozenset()])
def test_an_unread_or_absent_plan_falls_back_to_the_cited_paths(plan: Any) -> None:
    j = _judged(**{"1": "cites old/path.py"})
    got = expected_paths(_batch("x", 1), j, _facts(_issue(1)), plan=plan)
    assert got == Expected(frozenset({"old/path.py"}), "cited")


def test_a_pr_with_files_wins_over_the_plan() -> None:
    j = _judged(**{"1": "x"})
    facts = _facts(_issue(1), prs=[_pr("x", ["new/file.py"])])
    got = expected_paths(_batch("x", 1, dispatched=True), j, facts, plan=frozenset({"p/q.py"}))
    assert got == Expected(frozenset({"new/file.py"}), "pr")


def _plan_world() -> tuple[list[Batch], Judgements, Facts]:
    j = _judged(**{"1": "nothing cited", "2": "nothing cited"})
    batches = [_batch("b1", 1, dispatched=True), _batch("b2", 2, dispatched=True)]
    facts = _facts(_issue(1), _issue(2), prs=[_pr("b2", ["src/a/x.py"])])
    return batches, j, facts


def test_a_plan_glob_overlaps_another_batchs_literal_pr_path() -> None:
    batches, j, f = _plan_world()
    assert wave_overlaps(batches, j, f) == []
    (o,) = wave_overlaps(batches, j, f, plans={"b1": frozenset({"src/**/*.py"})})
    assert (o.a, o.b, o.paths) == ("b1", "b2", ("src/a/x.py",))
    assert (o.a_source, o.b_source) == ("plan", "pr")


def test_the_lines_name_each_sides_source() -> None:
    batches, j, f = _plan_world()
    plans = {"b1": frozenset({"src/**/*.py"})}
    (line,) = overlap_lines(batches, j, f, plans=plans)
    assert "`b1` (plan)" in line and "`b2` (PR)" in line
    (brief,) = overlap_brief_lines(batches[0], batches, j, f, plans=plans)
    assert "`b2` (PR)" in brief
    (brief2,) = overlap_brief_lines(batches[1], batches, j, f, plans=plans)
    assert "`b1` (plan)" in brief2


def test_overlap_line_defaults_a_side_to_cited() -> None:
    assert "(cited)" in overlap_line(Overlap(1, "a", "b", ("p.py",)), 2)


# ------------------------------------- l-errors-r2 (review): an unread plan is said, once


def test_an_unread_plan_is_said_once_by_the_verbs_and_the_brief() -> None:
    batches, j, f = _plan_world()
    plans: Any = {"b1": Unread("no ref origin/feat/batch-b1")}
    lines = overlap_lines(batches, j, f, plans=plans)
    assert lines == [
        "`b1`: plan not read (no ref origin/feat/batch-b1); its cited paths are compared"
    ]
    (brief,) = overlap_brief_lines(batches[1], batches, j, f, plans=plans)
    assert brief == (
        "- Batch `b1`: plan not read (no ref origin/feat/batch-b1); its cited paths are compared."
    )


def test_an_unread_plan_outside_the_compared_wave_is_not_said() -> None:
    _, j, f = _plan_world()
    batches = [_batch("b1", 1, dispatched=True), _batch("b2", 2, wave=2, dispatched=True)]
    plans: Any = {"b1": Unread("why")}
    assert overlap_lines(batches, j, f, only="b2", plans=plans) == []
    assert overlap_lines(batches, j, f, only="b1", plans=plans) != []
    assert overlap_lines(batches, j, f, plans={"b1": frozenset({"q.py"})}) == []


# ----------------------- an issue citation is no path (batch-driver-fixes R4-R6, #2070)


@pytest.mark.parametrize(
    ("text", "repos", "cited"),
    [
        (f"seen in {REPO}#2049: greet.sh fails", (), {"greet.sh"}),
        (f"({REPO}#2049)", (), set()),
        (f"`{REPO}#2049`", (), set()),
        (f"as in {REPO}#2049.", (), set()),
        (f"{REPO} has it, see Derio-Net/super-fr#1", (), set()),
        (f"{REPO} has it", ("Derio-Net/Super-FR",), set()),
        ("behind origin/main", (), set()),
        ("behind `origin/feat/x`.", (), set()),
        # kept: no rule names them
        (f"{REPO} has it", (), {REPO}),
        ("under docs/guide", (REPO,), {"docs/guide"}),
        ("docs/x.md#12", (), {"docs/x.md"}),
        ("a/b/c#3", (), {"a/b/c"}),
        ("./b/c#3", (), {"b/c"}),
        ("in .github/workflows/ci.yaml.", (), {".github/workflows/ci.yaml"}),  # dot kept
        ("go test ./...", (), set()),
        ("../..", (), set()),
        ("see ...docs/x.md", (), {"docs/x.md"}),
        ("../b/c.py", (), {"../b/c.py"}),
        ("origin/readme.md", (), {"origin/readme.md"}),
        ("b/c.py", (), {"b/c.py"}),
        (f"{REPO}/docs", (REPO,), {f"{REPO}/docs"}),
        (f"{REPO}#2049 and {REPO}/a.py", (), {f"{REPO}/a.py"}),
    ],
)
def test_cited_paths_leaves_out_what_names_no_file(
    text: str, repos: tuple[str, ...], cited: set[str]
) -> None:
    assert cited_paths(text, repos) == cited


def test_two_batches_that_mention_one_repo_share_only_the_file_both_name() -> None:
    said = f"see {REPO}#2049 in {REPO}, on origin/main"
    batches = [_batch("x", 1), _batch("y", 2)]
    facts = _facts(_issue(1, body=said), _issue(2, body=REPO))
    judged = _judged(**{"1": said, "2": said})
    assert expected_paths(batches[0], judged, facts).paths == frozenset()
    assert overlap_brief_lines(batches[0], batches, judged, facts) == []
    assert [s for s in suggest(judged, facts) if s.signal == "file"] == []

    judged = _judged(**{"1": f"{said}: greet.sh", "2": f"greet.sh, {said}"})
    (line,) = overlap_brief_lines(batches[0], batches, judged, facts)
    assert "also expects to change greet.sh. " in line
    assert [s.label for s in suggest(judged, facts) if s.signal == "file"] == ["greet.sh"]
