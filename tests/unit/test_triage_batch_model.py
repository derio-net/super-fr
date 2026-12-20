"""The batch model, its derived stages and the open-batch rule
(spec 2026-09-25-triage-batches §3.A, §3.E stage; Test Plan 1-2).

Everything here is pure: judgements and facts are constructed in memory, and
the one write (`save_batches`) goes to tmp_path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.triage.batch import (
    BatchConflictError,
    batch_branch,
    batch_item_id,
    batch_pr,
    batch_workflow,
    check_open_membership,
    derive_batch_stage,
    foreign_batch_prs,
    is_open,
    save_batches,
)
from fr.triage.errors import TriageError
from fr.triage.model import (
    JUDGEMENTS_SCHEMA,
    Batch,
    Facts,
    Issue,
    Judgements,
    PullRequest,
    TriageConfig,
    load_judgements,
)
from fr.triage.stage import derive_stage
from pydantic import ValidationError

REPO = "derio-net/super-fr"
BRANCH = "feat/batch-lifecycle"

_BASE: dict[str, Any] = {
    "schema": 2,
    "tiers": [{"n": 1, "title": "Now"}],
    "issues": {
        "super-fr#577": {"tier": 1},
        "super-fr#575": {"tier": 1},
        "super-fr#471": {"tier": 1},
    },
}


def _judgements(*batches: dict[str, Any]) -> Judgements:
    return Judgements.model_validate({**_BASE, "batches": list(batches)})


def _batch(bid: str = "lifecycle", ids: list[str] | None = None, **kw: Any) -> dict[str, Any]:
    return {"id": bid, "title": "t", "ids": ids or ["super-fr#577", "super-fr#575"], **kw}


def _dispatch(at: str = "2026-09-25T10:12:00Z", branch: str = BRANCH) -> dict[str, Any]:
    return {
        "kind": "dispatch",
        "at": at,
        "runner": "herdr",
        "handle": "w2:p1K",
        "branch": branch,
        "reserved_version": "4.22.0",
    }


def _cancel(at: str = "2026-09-26T08:00:00Z") -> dict[str, Any]:
    return {"kind": "cancel", "at": at, "reason": "split"}


def _pr(
    number: int,
    state: str,
    *,
    head: str = BRANCH,
    repo: str = REPO,
    created: str | None = None,
    author: str | None = "operator",
    cross_repo: bool | None = False,
) -> PullRequest:
    return PullRequest(
        repo=repo,
        number=number,
        title=f"pr {number}",
        state=state,  # type: ignore[arg-type]
        is_draft=False,
        url=f"https://github.com/{repo}/pull/{number}",
        head_ref=head,
        created_at=created,
        author=author,
        cross_repo=cross_repo,
    )


def _issue(number: int, *, state: str = "open", prs: list[PullRequest] = (), labels=()) -> Issue:
    return Issue(
        repo=REPO,
        number=number,
        title=f"issue {number}",
        state=state,  # type: ignore[arg-type]
        labels=list(labels),
        url=f"https://github.com/{REPO}/issues/{number}",
        prs=list(prs),
    )


def _facts(
    issues: list[Issue],
    *,
    prs: list[PullRequest] = (),
    batch_prs=(),
    viewer: str | None = "operator",
    config: dict[str, Any] | None = None,
) -> Facts:
    return Facts(
        schema=3,
        scope="derio-net--super-fr",
        kind="repo",
        collected_at="2026-09-26T00:00:00+00:00",
        repos=[REPO],
        issues=issues,
        prs=list(prs),
        batch_prs=list(batch_prs),
        viewer=viewer,
        config={REPO: TriageConfig.model_validate(config)} if config is not None else {},
    )


def _one(judgements: Judgements) -> Batch:
    (batch,) = judgements.batches
    return batch


# ------------------------------------------------------------ load checks


def test_a_case_variant_member_key_normalises_to_the_judged_key() -> None:
    batch = _one(_judgements(_batch(ids=["Super-FR#577"])))
    assert batch.ids == ["super-fr#577"]


def test_an_unjudged_member_is_refused() -> None:
    with pytest.raises(ValidationError, match=r"super-fr#999.*not judged"):
        _judgements(_batch(ids=["super-fr#577", "super-fr#999"]))


def test_a_malformed_member_key_is_refused() -> None:
    with pytest.raises(ValidationError, match="repo-name"):
        _judgements(_batch(ids=["577"]))


def test_empty_ids_are_refused() -> None:
    with pytest.raises(ValidationError, match="ids"):
        _judgements(_batch(ids=[]) | {"ids": []})


def test_case_colliding_batch_ids_are_refused() -> None:
    with pytest.raises(ValidationError, match=r"batch ids.*lifecycle"):
        _judgements(_batch("lifecycle"), _batch("Lifecycle", ids=["super-fr#471"]))


@pytest.mark.parametrize("bid", ["9lives", "has space", "a" * 41, ""])
def test_a_batch_id_outside_the_slug_grammar_is_refused(bid: str) -> None:
    with pytest.raises(ValidationError, match="batch id"):
        _judgements(_batch(bid))


def test_out_of_order_events_are_refused() -> None:
    with pytest.raises(ValidationError, match="time-ordered"):
        _judgements(
            _batch(events=[_cancel("2026-09-26T08:00:00Z"), _dispatch("2026-09-25T00:00:00Z")])
        )


def test_an_unknown_event_kind_is_refused() -> None:
    with pytest.raises(ValidationError):
        _judgements(_batch(events=[{"kind": "merge", "at": "2026-09-25T00:00:00Z"}]))


@pytest.mark.parametrize("dupe", ["super-fr#577", "Super-FR#577"])
def test_a_member_listed_twice_is_refused_naming_it(dupe: str) -> None:
    """Review r2p-f5: after normalisation, a key may appear once in a batch."""
    with pytest.raises(ValidationError, match=r"lists super-fr#577 more than once"):
        _judgements(_batch(ids=["super-fr#577", "super-fr#575", dupe]))


def test_members_in_two_repos_are_refused() -> None:
    base = {**_BASE, "issues": {**_BASE["issues"], "other#1": {"tier": 1}}}
    with pytest.raises(ValidationError, match="one repo"):
        Judgements.model_validate({**base, "batches": [_batch(ids=["super-fr#577", "other#1"])]})


def test_the_full_batch_shape_loads() -> None:
    batch = _one(
        _judgements(
            _batch(
                rationale="r",
                order=1,
                bump="minor",
                launch={"runner": "herdr", "harness": "claude", "model": "claude-opus-5-5"},
                events=[_dispatch(), _cancel()],
            )
        )
    )
    assert (batch.order, batch.bump, batch.launch.model) == (1, "minor", "claude-opus-5-5")
    assert [e.kind for e in batch.events] == ["dispatch", "cancel"]


def test_schema_1_loads_as_zero_batches() -> None:
    assert Judgements.model_validate({**_BASE, "schema": 1}).batches == []


# ------------------------------------------------------------------ write


def test_a_write_upgrades_schema_1_to_2_and_touches_only_the_batches_section(
    tmp_path: Path,
) -> None:
    path = tmp_path / "judgements.yaml"
    original = (
        "schema: 1\n"
        "# the agent's own comment survives\n"
        "tiers:\n  - {n: 1, title: Now}\n"
        "issues:\n  super-fr#577: {tier: 1, note: 'keep: me'}\n  super-fr#575: {tier: 1}\n"
    )
    path.write_text(original, encoding="utf-8")
    judgements = load_judgements(path)
    batch = Batch.model_validate(_batch())

    save_batches(path, [batch], read=judgements.batches)

    text = path.read_text(encoding="utf-8")
    assert text.startswith(f"schema: {JUDGEMENTS_SCHEMA}\n")
    assert "# the agent's own comment survives" in text
    assert "super-fr#577: {tier: 1, note: 'keep: me'}" in text
    again = load_judgements(path)
    assert again.batches == [batch]
    assert again.issues == judgements.issues


def test_a_write_replaces_an_existing_batches_section(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump({**_BASE, "batches": [_batch()]}), encoding="utf-8")

    save_batches(
        path,
        [Batch.model_validate(_batch("other", ids=["super-fr#471"]))],
        read=load_judgements(path).batches,
    )

    assert [b.id for b in load_judgements(path).batches] == ["other"]


def test_a_write_stores_only_the_launch_values_given(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump(_BASE), encoding="utf-8")

    save_batches(path, [Batch.model_validate(_batch(launch={"model": "m"}))], read=[])

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert raw["batches"][0]["launch"] == {"model": "m"}


def test_a_write_that_breaks_a_load_rule_is_refused_and_the_file_is_untouched(
    tmp_path: Path,
) -> None:
    path = tmp_path / "judgements.yaml"
    before = yaml.safe_dump(_BASE)
    path.write_text(before, encoding="utf-8")
    bad = Batch.model_validate(_batch(ids=["super-fr#999"]))  # valid alone, unjudged in the file

    with pytest.raises(TriageError, match="not judged"):
        save_batches(path, [bad], read=[])

    assert path.read_text(encoding="utf-8") == before


_REST = (
    "# the agent's own comment survives\n"
    "tiers:\n  - {n: 1, title: Now}\n"
    "issues:\n  super-fr#577: {tier: 1, note: 'keep: me'}\n  super-fr#575: {tier: 1}\n"
)


@pytest.mark.parametrize("quote", ['"', "'"])
def test_a_quoted_batches_key_is_replaced_not_duplicated(tmp_path: Path, quote: str) -> None:
    """Review r2p-f6: `"batches":` is the same top-level key as `batches:`."""
    path = tmp_path / "judgements.yaml"
    old = f"{quote}batches{quote}:\n  - {{id: old, title: t, ids: ['super-fr#577']}}\n"
    path.write_text(f"{quote}schema{quote}: 2\n{_REST}{old}", encoding="utf-8")

    save_batches(
        path,
        [Batch.model_validate(_batch("new", ids=["super-fr#575"]))],
        read=load_judgements(path).batches,
    )

    text = path.read_text(encoding="utf-8")
    assert text.count("batches") == 1
    assert text.startswith(f"schema: {JUDGEMENTS_SCHEMA}\n{_REST}batches:\n")
    assert [b.id for b in load_judgements(path).batches] == ["new"]


@pytest.mark.parametrize(
    ("head", "schema"),
    [
        ("---\n", "schema: 1\n"),
        ("---\n", '"schema": 1\n'),
        ("%YAML 1.1\n---\n", "'schema': 1\n"),
    ],
    ids=["plain", "quoted", "directive"],
)
def test_a_leading_document_marker_stays_one_document(
    tmp_path: Path, head: str, schema: str
) -> None:
    """Review r2p-f6: the schema line stays inside the one document, and every
    other byte of the file is kept."""
    path = tmp_path / "judgements.yaml"
    path.write_text(f"{head}{schema}{_REST}", encoding="utf-8")
    batch = Batch.model_validate(_batch())

    save_batches(path, [batch], read=[])

    text = path.read_text(encoding="utf-8")
    assert text.startswith(f"{head}schema: {JUDGEMENTS_SCHEMA}\n{_REST}batches:\n")
    assert load_judgements(path).batches == [batch]


def test_a_document_end_marker_keeps_the_batches_inside_the_document(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(f"---\nschema: 2\n{_REST}...\n", encoding="utf-8")
    batch = Batch.model_validate(_batch())

    save_batches(path, [batch], read=[])

    text = path.read_text(encoding="utf-8")
    assert text.startswith(f"---\nschema: {JUDGEMENTS_SCHEMA}\n{_REST}batches:\n")
    assert text.endswith("...\n")
    assert load_judgements(path).batches == [batch]


@pytest.mark.parametrize("head", ["---\n", "# c\n---\n", "%YAML 1.1\n---\n"])
def test_a_prepended_key_goes_after_the_document_start(head: str) -> None:
    """The prepend path (no matching key at all) respects `---` too."""
    from fr.triage.batch import _replace_top_level

    out = _replace_top_level(f"{head}tiers: []\n", "schema", "schema: 2\n", prepend=True)
    assert out == f"{head}schema: 2\ntiers: []\n"


def test_a_write_keeps_every_other_byte(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    head = f"schema: {JUDGEMENTS_SCHEMA}\n"
    path.write_text("schema: 2\n" + _REST, encoding="utf-8")

    save_batches(path, [Batch.model_validate(_batch())], read=[])

    text = path.read_text(encoding="utf-8")
    assert text[: len(head + _REST)] == head + _REST
    assert yaml.safe_load(text[len(head + _REST) :]).keys() == {"batches"}


def test_a_write_over_batches_changed_since_they_were_read_is_refused(tmp_path: Path) -> None:
    """Review r2p-f7: compare before write, so a concurrent edit is never lost."""
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump({**_BASE, "batches": [_batch("a", ids=["super-fr#577"])]}))
    read = load_judgements(path).batches
    path.write_text(  # someone else adds batch b in between
        yaml.safe_dump(
            {
                **_BASE,
                "batches": [_batch("a", ids=["super-fr#577"]), _batch("b", ids=["super-fr#471"])],
            }
        )
    )
    before = path.read_text(encoding="utf-8")

    with pytest.raises(TriageError, match="changed since it was read; re-run"):
        save_batches(
            path, [*read, Batch.model_validate(_batch("c", ids=["super-fr#575"]))], read=read
        )

    assert path.read_text(encoding="utf-8") == before


# ------------------------------------------------------------------ stages


def _stage(events: list[dict[str, Any]], facts: Facts) -> str:
    return derive_batch_stage(_one(_judgements(_batch(events=events))), facts)


def test_no_events_is_proposed() -> None:
    assert _stage([], _facts([_issue(577), _issue(575)])) == "proposed"


def test_a_last_cancel_is_cancelled() -> None:
    assert _stage([_dispatch(), _cancel()], _facts([_issue(577), _issue(575)])) == "cancelled"


def test_a_dispatch_with_no_pr_on_its_branch_is_dispatched() -> None:
    assert _stage([_dispatch()], _facts([_issue(577), _issue(575)])) == "dispatched"


def test_a_redispatch_after_cancel_is_dispatched() -> None:
    events = [_dispatch("2026-09-25T00:00:00Z"), _cancel(), _dispatch("2026-09-27T00:00:00Z")]
    assert _stage(events, _facts([_issue(577), _issue(575)])) == "dispatched"


def test_an_open_pr_on_the_branch_is_pr_open() -> None:
    pr = _pr(50, "OPEN")
    assert (
        _stage([_dispatch()], _facts([_issue(577, prs=[pr]), _issue(575, prs=[pr])])) == "pr-open"
    )


def test_a_merged_pr_with_every_member_closed_is_merged() -> None:
    pr = _pr(50, "MERGED")
    facts = _facts([_issue(577, state="closed", prs=[pr]), _issue(575, state="closed", prs=[pr])])
    assert _stage([_dispatch()], facts) == "merged"


def test_a_merged_pr_with_a_member_still_open_is_partial() -> None:
    pr = _pr(50, "MERGED")
    facts = _facts([_issue(577, state="closed", prs=[pr]), _issue(575)])
    assert _stage([_dispatch()], facts) == "partial"


def test_a_pr_closed_unmerged_is_abandoned() -> None:
    pr = _pr(50, "CLOSED")
    assert _stage([_dispatch()], _facts([_issue(577, prs=[pr]), _issue(575)])) == "abandoned"


def test_the_highest_pr_number_on_the_branch_wins() -> None:
    old, new = _pr(50, "CLOSED"), _pr(61, "OPEN")
    facts = _facts([_issue(577, prs=[new, old]), _issue(575)])
    batch = _one(_judgements(_batch(events=[_dispatch()])))
    assert batch_pr(batch, facts) == new
    assert derive_batch_stage(batch, facts) == "pr-open"


def test_a_pr_on_another_branch_or_repo_is_not_the_batch_pr() -> None:
    elsewhere = [_pr(70, "OPEN", head="feat/other"), _pr(71, "OPEN", repo="derio-net/other")]
    facts = _facts([_issue(577, prs=elsewhere), _issue(575)], prs=elsewhere)
    assert _stage([_dispatch()], facts) == "dispatched"


def test_an_unlinked_open_pr_on_the_branch_is_found_in_facts_prs() -> None:
    assert _stage([_dispatch()], _facts([_issue(577), _issue(575)], prs=[_pr(52, "OPEN")])) == (
        "pr-open"
    )


def test_batch_prs_find_a_merged_pr_with_no_closes_lines_and_give_partial() -> None:
    facts = _facts([_issue(577), _issue(575)], batch_prs=[_pr(40, "MERGED")])
    assert _stage([_dispatch()], facts) == "partial"


# gh#936: a batch PR is one from this repository, by an allowed author. A head
# branch NAME is chosen by whoever opens the PR, a fork included, so the name
# alone never attributes a PR the unattended driver would then merge.


def test_a_fork_pr_on_the_batch_branch_is_not_the_batch_pr() -> None:
    fork = _pr(80, "OPEN", cross_repo=True)
    facts = _facts([_issue(577, prs=[fork]), _issue(575)], prs=[fork])
    assert _stage([_dispatch()], facts) == "dispatched"


def test_a_foreign_author_pr_on_the_batch_branch_is_not_the_batch_pr() -> None:
    foreign = _pr(81, "OPEN", author="mallory")
    facts = _facts([_issue(577), _issue(575)], prs=[foreign])
    assert _stage([_dispatch()], facts) == "dispatched"


def test_an_own_author_pr_is_the_batch_pr_and_author_case_does_not_matter() -> None:
    own = _pr(82, "OPEN", author="Operator")
    facts = _facts([_issue(577), _issue(575)], prs=[own])
    batch = _one(_judgements(_batch(events=[_dispatch()])))
    assert batch_pr(batch, facts) == own


def test_a_foreign_pr_never_outranks_the_batchs_own_pr() -> None:
    own, foreign = _pr(82, "OPEN"), _pr(90, "OPEN", author="mallory")
    facts = _facts([_issue(577, prs=[own]), _issue(575)], prs=[foreign])
    batch = _one(_judgements(_batch(events=[_dispatch()])))
    assert batch_pr(batch, facts) == own


def test_the_configured_allow_list_replaces_the_authenticated_user() -> None:
    bot, me = _pr(83, "OPEN", author="fr-bot"), _pr(84, "OPEN", author="operator")
    batch = _one(_judgements(_batch(events=[_dispatch()])))
    facts = _facts([_issue(577), _issue(575)], prs=[bot], config={"pr_authors": ["FR-Bot"]})
    assert batch_pr(batch, facts) == bot
    facts = _facts([_issue(577), _issue(575)], prs=[me], config={"pr_authors": ["fr-bot"]})
    assert batch_pr(batch, facts) is None


@pytest.mark.parametrize(
    ("author", "cross_repo", "viewer"),
    [(None, False, "operator"), ("operator", None, "operator"), ("operator", False, None)],
    ids=["author-unread", "origin-unread", "no-authenticated-user"],
)
def test_an_identity_that_was_never_read_is_not_trusted(
    author: str | None, cross_repo: bool | None, viewer: str | None
) -> None:
    pr = _pr(85, "OPEN", author=author, cross_repo=cross_repo)
    facts = _facts([_issue(577), _issue(575)], prs=[pr], viewer=viewer)
    assert _stage([_dispatch()], facts) == "dispatched"


def test_foreign_batch_prs_name_each_open_refused_pr_with_its_reason() -> None:
    fork = _pr(80, "OPEN", cross_repo=True)
    foreign = _pr(81, "OPEN", author="mallory")
    closed = _pr(79, "CLOSED", author="mallory")  # nothing left to refuse
    own = _pr(82, "OPEN")
    facts = _facts([_issue(577, prs=[own]), _issue(575)], prs=[fork, foreign, closed])
    batch = _one(_judgements(_batch(events=[_dispatch()])))
    got = {(f.pr.number, f.reason) for f in foreign_batch_prs(batch, facts)}
    assert got == {(80, "opened from a fork"), (81, "by mallory, not an allowed author")}


# Review r2p-f1: a redispatch after an abandoned PR. Only a PR created at or
# after the LAST dispatch belongs to the current dispatch.
_FIRST, _SECOND = "2026-09-25T00:00:00Z", "2026-09-27T00:00:00Z"
_ABANDONED = _pr(50, "CLOSED", created="2026-09-25T06:00:00Z")


def test_a_redispatch_after_an_abandoned_pr_is_dispatched() -> None:
    facts = _facts([_issue(577, prs=[_ABANDONED]), _issue(575)])
    assert _stage([_dispatch(_FIRST)], facts) == "abandoned"
    assert _stage([_dispatch(_FIRST), _dispatch(_SECOND)], facts) == "dispatched"


def test_a_new_pr_after_the_redispatch_is_pr_open() -> None:
    new = _pr(51, "OPEN", created="2026-09-27T06:00:00Z")
    facts = _facts([_issue(577, prs=[_ABANDONED, new]), _issue(575)])
    assert _stage([_dispatch(_FIRST), _dispatch(_SECOND)], facts) == "pr-open"


def test_a_merged_no_closes_pr_after_the_redispatch_is_found() -> None:
    lost = _pr(52, "MERGED", created="2026-09-27T06:00:00Z")
    facts = _facts([_issue(577, prs=[_ABANDONED]), _issue(575)], batch_prs=[lost])
    batch = _one(_judgements(_batch(events=[_dispatch(_FIRST), _dispatch(_SECOND)])))
    assert batch_pr(batch, facts) == lost
    assert derive_batch_stage(batch, facts) == "partial"


def test_a_pr_created_exactly_at_the_dispatch_belongs_to_it() -> None:
    at = _pr(53, "OPEN", created=_SECOND)
    facts = _facts([_issue(577), _issue(575)], prs=[at])
    assert _stage([_dispatch(_FIRST), _dispatch(_SECOND)], facts) == "pr-open"


def test_identity_is_repo_plus_batch_id() -> None:
    from fr_dispatch.work_item import run_item_id

    assert batch_branch(Batch.model_validate(_batch())) == BRANCH
    assert batch_branch(Batch.model_validate(_batch(skill="debug"))) == "fix/batch-lifecycle"
    assert batch_item_id(REPO, "lifecycle") == run_item_id(REPO, "batch-lifecycle")


# --------------------------------------------------------------------- skill


def test_a_batch_without_skill_loads_as_goal() -> None:
    assert Batch.model_validate(_batch()).skill == "goal"


def test_skill_debug_loads() -> None:
    assert Batch.model_validate(_batch(skill="debug")).skill == "debug"


def test_skill_other_is_refused() -> None:
    with pytest.raises(ValidationError):
        Batch.model_validate(_batch(skill="other"))


def test_batch_workflow_is_fr_goal_or_fr_debugging_by_skill() -> None:
    assert batch_workflow(Batch.model_validate(_batch())) == "fr-goal"
    assert batch_workflow(Batch.model_validate(_batch(skill="debug"))) == "fr-debugging"


def test_save_batches_of_a_goal_batch_writes_no_skill_key(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump(_BASE), encoding="utf-8")

    save_batches(path, [Batch.model_validate(_batch())], read=[])

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert "skill" not in raw["batches"][0]


def test_save_batches_of_a_debug_batch_writes_skill_debug(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump(_BASE), encoding="utf-8")

    save_batches(path, [Batch.model_validate(_batch(skill="debug"))], read=[])

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert raw["batches"][0]["skill"] == "debug"


# ------------------------------------------------------- open-batch rule


def test_a_key_in_two_open_batches_is_refused() -> None:
    judgements = _judgements(_batch("a"), _batch("b", ids=["super-fr#577"]))
    with pytest.raises(BatchConflictError, match=r"super-fr#577.*\ba\b.*\bb\b"):
        check_open_membership(judgements.batches, _facts([_issue(577), _issue(575)]))


@pytest.mark.parametrize(
    ("events", "prs", "closed"),
    [
        ([_dispatch(), _cancel()], [], set()),  # cancelled
        ([_dispatch()], [_pr(50, "MERGED")], {577}),  # partial: 575 still open
        ([_dispatch()], [_pr(50, "CLOSED")], set()),  # abandoned
    ],
    ids=["cancelled", "partial", "abandoned"],
)
def test_members_of_a_closed_out_batch_are_released(
    events: list[dict[str, Any]], prs: list[PullRequest], closed: set[int]
) -> None:
    judgements = _judgements(_batch("a", events=events), _batch("b", ids=["super-fr#575"]))
    facts = _facts(
        [
            _issue(577, state="closed" if 577 in closed else "open", prs=prs),
            _issue(575, prs=prs),
        ]
    )
    first = judgements.batches[0]
    assert not is_open(first, facts)
    check_open_membership(judgements.batches, facts)  # no raise


def test_a_proposed_batch_is_open() -> None:
    batch = _one(_judgements(_batch()))
    assert is_open(batch, _facts([_issue(577), _issue(575)]))


# ---------------------------------------------------- issue stage in-progress


def test_the_in_progress_label_gives_in_progress() -> None:
    issue = _issue(1, labels=["fr:in-progress"])
    assert derive_stage(issue, []) == "in-progress"


def test_a_linked_pr_outranks_in_progress() -> None:
    draft = _pr(9, "OPEN").model_copy(update={"is_draft": True})
    assert derive_stage(_issue(1, labels=["fr:in-progress"]), [draft]) == "pr-draft"


def test_in_progress_outranks_blocked() -> None:
    assert derive_stage(_issue(1, labels=["blocked", "fr:in-progress"]), []) == "in-progress"


# ------------------------------------- the archive_conflict event (merge-truth R12, §E)

_ARCHIVE_CONFLICT = {
    "kind": "archive_conflict", "at": "2026-10-14T10:00:00Z", "head": "sha-7", "pr": 7,
    "delivered": "session", "handle": "derio-net/super-fr/run/closeout-b1",
}  # fmt: skip


def _with_events(schema: int, *events: dict[str, Any]) -> dict[str, Any]:
    dispatch = {"kind": "dispatch", "at": "2026-10-14T09:00:00Z", "runner": "fake",
                "handle": "h", "branch": "feat/batch-b1"}  # fmt: skip
    return {
        "schema": schema,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {"super-fr#1": {"tier": 1}},
        "batches": [
            {"id": "b1", "title": "b1", "ids": ["super-fr#1"], "events": [dispatch, *events]}
        ],
    }


@pytest.mark.parametrize("delivered", ["session", "fresh", "held"])
def test_archive_conflict_event_round_trips(delivered: str) -> None:
    from fr.triage.model import ArchiveConflictEvent

    doc = _with_events(11, {**_ARCHIVE_CONFLICT, "delivered": delivered})
    event = Judgements.model_validate(doc).batches[0].events[-1]
    assert isinstance(event, ArchiveConflictEvent)
    assert (event.head, event.pr, event.delivered) == ("sha-7", 7, delivered)
    again = Judgements.model_validate(
        Judgements.model_validate(doc).model_dump(mode="json", by_alias=True)
    )
    assert again.batches[0].events[-1] == event
    with pytest.raises(ValidationError):  # a schema-10 file cannot carry it
        Judgements.model_validate(_with_events(10, _ARCHIVE_CONFLICT))


def test_current_judgements_schema_is_written_and_older_ones_are_read(tmp_path: Path) -> None:
    from fr.triage.model import JUDGEMENTS_READS

    assert JUDGEMENTS_SCHEMA == 18
    assert JUDGEMENTS_READS == tuple(range(1, JUDGEMENTS_SCHEMA + 1))
    for schema in JUDGEMENTS_READS:
        assert Judgements.model_validate({"schema": schema}).schema_ == schema
    path = tmp_path / "judgements.yaml"
    path.write_text(
        "schema: 9\ntiers:\n  - {n: 1, title: Now}\n"
        "issues:\n  super-fr#577: {tier: 1}\n  super-fr#575: {tier: 1}\n",
        "utf-8",
    )
    save_batches(path, [Batch.model_validate(_batch())], read=load_judgements(path).batches)
    assert path.read_text("utf-8").startswith(f"schema: {JUDGEMENTS_SCHEMA}\n")
