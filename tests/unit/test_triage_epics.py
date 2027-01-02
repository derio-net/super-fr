"""Native relationship facts and the separate author-trusted epic projection."""

import base64
import html
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.epic.links import Charts
from fr.ghclient import UnsupportedForgeOperation
from fr.issue_relations import ChildState, IssueState, NativeSnapshot, QualifiedIssue
from fr.triage.admit import admit_marker, content_digest
from fr.triage.batch import save_batches
from fr.triage.batch_drive import drive_pass
from fr.triage.charts import RepoCharts
from fr.triage.check import classify
from fr.triage.collect import collect_facts, collect_facts_counted
from fr.triage.epics import EpicRelationships, UnmetNeed
from fr.triage.errors import ForgeError
from fr.triage.intake import stored_reason
from fr.triage.kanban import build_board
from fr.triage.kanban_render import render_board
from fr.triage.lifecycle import workstreams
from fr.triage.model import (
    FACTS_SCHEMA,
    JUDGEMENTS_SCHEMA,
    CancelEvent,
    Facts,
    Judgements,
    Scope,
    TriageConfig,
    load_judgements,
)
from fr.triage.privacy import PrivacyError, VisibilityUnreadable, guard_state, state_keys
from fr.triage.render import epic_order_warning, render_issues, render_overview
from fr.triage.roadmap import initiatives
from fr.triage.roadmap_links import dependencies
from fr.triage.roadmap_render import render_roadmap
from fr.triage.views import drive_snapshot, next_up
from pydantic import ValidationError

from tests.unit.epic_helpers import EPIC, git_repo, write_epic
from tests.unit.settings_repo import git
from tests.unit.triage_fixtures import NOW, FakeForge, _issue, _pr_closing

REPO = "team/product"
PARENT = f"{REPO}#10"
CHILD = f"{REPO}#11"
SCOPE = Scope(kind="repo", target=REPO)


def test_old_facts_do_not_infer_membership_and_new_facts_keep_unknown_distinct_from_empty():
    doc = dict(scope=REPO, kind="repo", collected_at="2026-12-20", repos=[REPO], issues=[])
    old = Facts.model_validate({**doc, "schema": 25})
    assert old.native_parents() == {}
    for complete in (False, True):
        facts = Facts.model_validate(
            {**doc, "other_parents": {PARENT: {"state": "open", "complete": complete}}}
        )
        assert facts.native_parents()[PARENT].complete is complete
        assert facts.native_parents()[PARENT].children == {}
        assert Facts.model_validate(facts.to_json()) == facts
        assert facts.to_json()["schema"] == FACTS_SCHEMA


@pytest.mark.parametrize(
    "epic",
    [
        {"epic": "product/10"},
        {"epic": "product#10", "ids": []},
        {"epic": None},
        {"epic": "product#0"},
        {"epic": "product#010"},
    ],
)
def test_invalid_epic_feature_keys(epic):
    with pytest.raises(ValidationError):
        Judgements.model_validate(
            {"schema": JUDGEMENTS_SCHEMA, "features": [{"rank": 1, "title": "E", **epic}]}
        )


def test_saved_facts_reject_a_slug_the_body_parser_rejects():
    forge = _forge([_raw(10, body=_index())], sub_issues={(REPO, 10): ()})
    facts = collect_facts(forge, SCOPE, now=NOW).to_json()
    facts["epics"][PARENT]["slug"] = ".hidden"
    with pytest.raises(ValidationError, match="invalid epic index slug"):
        Facts.model_validate(facts)


def test_epic_feature_requires_new_stamp_and_round_trips_without_synthesized_members():
    features = [
        dict(rank=1, title="E", epic="Product#10", why="worth it", start="/fr-goal"),
        dict(rank=2, title="M", ids=["Product#11"]),
    ]
    with pytest.raises(ValidationError, match="schema 18"):
        Judgements.model_validate({"schema": 17, "features": features})
    current = Judgements.model_validate({"schema": JUDGEMENTS_SCHEMA, "features": features})
    raw = current.model_dump(by_alias=True)
    assert raw["features"] == [
        {**features[0], "epic": "product#10"},
        {**features[1], "ids": ["product#11"], "why": "", "start": ""},
    ]
    assert Judgements.model_validate(raw) == current


@pytest.mark.parametrize("schema", [16, 17, JUDGEMENTS_SCHEMA])
def test_engine_preserves_features_and_driver_history(tmp_path: Path, schema: int):
    feature_line = "epic: product#10" if schema == JUDGEMENTS_SCHEMA else "ids: [product#11]"
    old_wave = "\n  wave: 1" if schema < 17 else ""
    path = tmp_path / "judgements.yaml"
    path.write_text(f"""schema: {schema}
features:
- rank: 1
  title: Preserve this
  {feature_line}  # hand-edited
tiers: [{{n: 1, title: First}}]
issues:
  product#11: {{tier: 1, cx: S}}
batches:
- id: old
  title: Old
  ids: [product#11]
  events:
  - {{kind: cancel, at: '2026-12-19T00:00:00Z'}}
queues:
- repo: team/product
  scope: team--product
  base: main{old_wave}
  events:
  - {{kind: queue_halt, at: '2026-12-19T00:00:00Z', state: held, detail: stop, land: push}}
""")
    old = load_judgements(path)
    new = save_batches(path, old.batches, read=old.batches)
    assert new.schema_ == JUDGEMENTS_SCHEMA
    assert new.queues == old.queues
    assert new.features == old.features
    assert f"{feature_line}  # hand-edited" in path.read_text()
    assert new.batches[0].events == old.batches[0].events


def _raw(number: int, state: str = "OPEN", **extra: Any) -> dict[str, Any]:
    return {
        **_issue(number, title=f"Work {number}"),
        "state": state,
        "body": "",
        "labels": [],
        "author": {"login": "operator"},
        "url": f"https://github.com/{REPO}/issues/{number}",
        **extra,
    }


def _child(number: int, state: str = "open", repo: str = REPO) -> ChildState:
    return ChildState(QualifiedIssue(repo, number), IssueState(state))


def _index(*rows: tuple[str, int | None, list[str]], slug: str = "example") -> str:
    payload = {
        "slug": slug,
        "sub_features": [
            {"id": sid, "issue": f"#{number}" if number is not None else None, "needs": needs}
            for sid, number, needs in rows
        ],
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    return f"\n<!-- fr-epic:{slug} -->\n<!-- fr-epic-data: {encoded} -->\n<!-- /fr-epic -->\n"


def _judged(*numbers: int, **extra: Any) -> Judgements:
    return Judgements.model_validate(
        {
            "schema": JUDGEMENTS_SCHEMA,
            "tiers": [{"n": 1, "title": "First"}],
            "issues": {f"product#{n}": {"tier": 1, "cx": "S"} for n in numbers},
            **extra,
        }
    )


def _forge(raw: list[dict[str, Any]], **extra: Any) -> FakeForge:
    return FakeForge(issues={REPO: raw}, prs={REPO: []}, **extra)


def _parent_calls(forge: FakeForge) -> list[tuple[str, int]]:
    return [
        (args["repo"], args["number"])
        for method, args in forge.calls
        if method == "list_sub_issues"
    ]


@pytest.fixture
def local_authors(monkeypatch):
    """Only the local collecting pass grants this login extra authority."""
    config = TriageConfig(pr_authors=["author"])
    config._owner_repo = REPO
    monkeypatch.setattr(
        "fr.triage.collect.read_config_lenient",
        lambda forge, repo: (config if repo == REPO else None, ()),
    )


def test_local_epic_order_is_not_shared_but_native_evidence_and_independent_order_are(
    local_authors,
):
    body = _index(("S1", 11, []), ("S2", 12, ["S1"]))
    forge = _forge(
        [
            _raw(10, body=body, author={"login": "author"}, authorAssociation="NONE"),
            _raw(11, nativeParent=PARENT),
            _raw(12),
            _raw(13, body="x" * 2500 + _index(), author={"login": "author"}),
            _raw(14, body=_index(), authorAssociation="NONE"),  # The viewer.
        ],
        associations={REPO: {13: "MEMBER"}},
        sub_issues={(REPO, 10): (_child(11), _child(12)), (REPO, 13): (), (REPO, 14): ()},
    )
    live = collect_facts(forge, SCOPE, now=NOW)
    saved = Facts.model_validate(live.to_json())
    assert forge.association_calls == [REPO]
    assert set(saved.epics) == {f"{REPO}#13", f"{REPO}#14"}
    assert saved.issues[0].body == "" and saved.issues[3].body == "x" * 2000
    assert saved.native_parents() == live.native_parents()
    assert saved.native_parents()[PARENT].children == {CHILD: "open", f"{REPO}#12": "open"}
    ranked = _judged(12, batches=[{"id": "later", "title": "Later", "ids": ["product#12"]}])
    assert "Epic order warning" in render_overview(live, ranked)
    assert "Epic order warning" not in render_overview(saved, ranked)


def test_regular_configured_author_keeps_index_without_an_association(monkeypatch):
    config = TriageConfig(pr_authors=["author"])
    monkeypatch.setattr("fr.triage.collect.read_config_lenient", lambda forge, repo: (config, ()))
    forge = _forge(
        [_raw(10, body=_index(), author={"login": "author"})],
        sub_issues={(REPO, 10): ()},
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    assert PARENT in Facts.model_validate(facts.to_json()).epics
    assert not forge.association_calls


@pytest.mark.parametrize("route", ["judged", "ranked", "backlink"])
@pytest.mark.parametrize("association", ["COLLABORATOR", "NONE", "unreadable"])
def test_individual_index_needs_independent_proof_to_survive(
    route, association, local_authors, monkeypatch
):
    parent = _raw(10, "CLOSED", body=_index(), author={"login": "author"})
    forge = _forge(
        [_raw(11, nativeParent=PARENT)] if route == "backlink" else [],
        closed={(REPO, 10): parent},
        sub_issues={(REPO, 10): (_child(11),)},
    )

    def read_association(*, repo, number):
        assert (repo, number) == (REPO, 10)
        if association == "unreadable":
            raise ForgeError("association unavailable")
        return association

    monkeypatch.setattr(forge, "issue_association", read_association)
    live = collect_facts(
        forge,
        SCOPE,
        now=NOW,
        judged=["product#10"] if route == "judged" else [],
        ranked_epics=["product#10"] if route == "ranked" else [],
    )
    saved = Facts.model_validate(live.to_json())
    assert PARENT in live.epics
    assert (PARENT in saved.epics) == (association == "COLLABORATOR")
    assert (PARENT in saved.other_parents) == (route != "judged")
    assert saved.native_parents()[PARENT] == live.native_parents()[PARENT]
    assert saved.native_parents()[PARENT].children == {CHILD: "open"}


@pytest.mark.parametrize("disk", [False, True])
def test_local_index_and_author_are_not_carried_to_a_partial_refresh(disk, local_authors):
    other = "team/other"
    scope = Scope.group([REPO, other])
    parent = _raw(10, "CLOSED", body=_index(), author={"login": "author"}, authorAssociation="NONE")
    forge = FakeForge(
        issues={REPO: [_raw(11, nativeParent=PARENT)], other: [_raw(10, body=_index())]},
        prs={REPO: [], other: []},
        closed={(REPO, 10): parent},
        sub_issues={(REPO, 10): (_child(11),), (other, 10): ()},
    )
    first = collect_facts(forge, scope, now=NOW)
    assert PARENT in first.other_parents and PARENT in first.epics
    prior = Facts.model_validate(first.to_json()) if disk else first
    fresh, _ = collect_facts_counted(forge, scope, now=NOW, only=[other], previous=prior)
    assert set(fresh.epics) == {f"{other}#10"}
    assert fresh.other_parents[PARENT] == first.other_parents[PARENT]
    assert not fresh.config_for(REPO).pr_authors
    assert _parent_calls(forge).count((REPO, 10)) == 1
    # A new judgement can view a carried parent. Never let the old login grant admit it.
    for association in ("NONE", "OWNER"):
        parent["authorAssociation"] = association
        viewed, _ = collect_facts_counted(
            forge, scope, now=NOW, only=[other], previous=prior, judged=["product#10"]
        )
        assert (PARENT in viewed.epics) == (association == "OWNER")
        assert viewed.native_parents()[PARENT].children == {CHILD: "open"}
    parent["url"] = "https://github.com/elsewhere/product/issues/10"
    failed, _ = collect_facts_counted(
        forge, scope, now=NOW, only=[other], previous=prior, judged=["product#10"]
    )
    assert PARENT not in failed.epics
    assert not failed.native_parents()[PARENT].complete
    assert failed.native_parents()[PARENT].children == {CHILD: "open"}


def test_collect_bounds_details_and_reads_index_before_display_truncation():
    index = _index(("S1", 11, []))
    omitted = _raw(15, body=index, author=None, authorAssociation="OWNER")
    outsider = _raw(
        14,
        body=index + " private outsider text",
        author={"login": "outsider"},
        authorAssociation="NONE",
    )
    member = _raw(16, body=index, author={"login": "helper"}, authorAssociation="COLLABORATOR")
    malformed = _raw(13, body=index.replace("/fr-epic", "/fr-epics"), nativeChildCount=1)
    forge = _forge(
        [
            _raw(10, body="x" * 2500 + index, nativeChildCount=2),
            _raw(11, nativeParent=PARENT),
            malformed,
            outsider,
            omitted,
            member,
            _raw(19, nativeParent="private/secret#20"),
            _raw(21, nativeParent=f"{REPO}#20"),
            *(_raw(n) for n in range(100, 160)),
        ],
        closed={(REPO, 20): _raw(20, "CLOSED")},
        sub_issues={
            (REPO, 10): (_child(11), _child(12, "closed")),
            (REPO, 13): ForgeError("failed"),
            (REPO, 16): UnsupportedForgeOperation("list_sub_issues", "other"),
            (REPO, 20): (_child(21),),
        },
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    assert _parent_calls(forge) == [(REPO, n) for n in (10, 13, 16, 20)]
    assert [args["number"] for method, args in forge.calls if method == "view_issue"] == [20]
    assert sorted(facts.epics) == [PARENT, f"{REPO}#16"]
    assert facts.issues[0].body == "x" * 2000
    assert next(i for i in facts.issues if i.number == 14).body == ""
    native = facts.native_parents()
    assert native[PARENT].children == {CHILD: "open", f"{REPO}#12": "closed"}
    assert native[PARENT].complete
    assert not native[f"{REPO}#13"].complete and not native[f"{REPO}#16"].complete
    result = classify(facts, _judged()).to_json()
    assert result["closed_parents_with_open_children"] == {f"{REPO}#20": [f"{REPO}#21"]}
    assert result["open_epics_without_feature"] == [PARENT, f"{REPO}#16"]
    assert "private/secret" not in json.dumps(facts.to_json())


@pytest.mark.parametrize("with_active", [False, True])
@pytest.mark.parametrize("failed", [False, True])
def test_reopened_parent_keeps_both_history_windows_and_active_pr(with_active, failed):
    class WindowForge(FakeForge):
        def list_prs(self, *, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
            return super().list_prs(repo=repo, state=state, limit=limit)[:limit]

    def pr(number, n=1189, state="MERGED"):
        raw = _pr_closing(owner="team", name="product", number=n, pr_number=number)
        return {**raw, "state": state, "isDraft": False}

    members = [1191, 1192, 1193]
    prs = [{**pr(n), "closingIssuesReferences": []} for n in range(1600, 1400, -1)]
    prs += [pr(1195), pr(1194, n=1170)]
    if with_active:
        prs += [pr(1196, state="OPEN")]
    forge = WindowForge(
        issues={
            REPO: [
                _raw(1189, nativeChildCount=3),
                _raw(1170),
                *(_raw(n) if failed else _raw(n, nativeParent=f"{REPO}#1189") for n in members),
            ]
        },
        prs={REPO: prs},
        sub_issues={
            (REPO, 1189): ForgeError("not read") if failed else tuple(map(_child, members))
        },
    )
    judgements = _judged(1189, 1170)
    for window in (200, 1000):
        facts = collect_facts(forge, SCOPE, now=NOW, pr_limit=window)
        issue = next(i for i in facts.issues if i.number == 1189)
        assert issue.stage == ("pr-ready" if with_active else "backlog")
        assert (1195 in [p.number for p in issue.prs]) == (window == 1000)
        assert [i.number for i in classify(facts, judgements).settled] == (
            [1170] if window == 1000 else []
        )
        row = re.search(
            r'<details class="row"[^>]*data-key="product#1189"[^>]*>',
            render_issues(facts, judgements),
        )
        assert row and f'data-f-stage="{issue.stage}"' in row[0]


def test_partial_refresh_uses_fresh_state_in_both_directions_and_fails_closed():
    other = "team/other"
    scope = Scope.group([REPO, other])
    ref = f"{other}#11"
    forge = FakeForge(
        issues={
            REPO: [_raw(10, nativeChildCount=1), _raw(12)],
            other: [_raw(11, nativeParent=PARENT)],
        },
        prs={REPO: [], other: []},
        closed={(other, 11): _raw(11, "CLOSED", nativeParent=PARENT)},
        sub_issues={(REPO, 10): (_child(11, repo=other),)},
    )
    first = collect_facts(forge, scope, now=NOW)
    assert first.native_parents()[PARENT].children == {ref: "open"}
    forge.sub_issues[(REPO, 10)] = (_child(11, "closed", repo=other),)
    parent_fresh, _ = collect_facts_counted(forge, scope, now=NOW, only=[REPO], previous=first)
    assert parent_fresh.native_parents()[PARENT].children == {ref: "closed"}
    assert classify(parent_fresh, _judged()).parents_with_all_children_closed == [PARENT]
    forge.issues[other] = []
    child_fresh, _ = collect_facts_counted(
        forge,
        scope,
        now=NOW,
        only=[other],
        previous=first,
        judged=["other#11"],
    )
    assert child_fresh.native_parents()[PARENT].children == {ref: "closed"}
    assert classify(child_fresh, _judged()).parents_with_all_children_closed == [PARENT]
    forge.issues[other] = [_raw(11, nativeParent=f"{REPO}#12")]
    moved, _ = collect_facts_counted(forge, scope, now=NOW, only=[other], previous=first)
    native = moved.native_parents()
    assert not native[PARENT].complete and native[PARENT].children == {}
    assert native[f"{REPO}#12"].children == {ref: "open"}
    forge.failing[other] = "scope read failed"
    failed, _ = collect_facts_counted(forge, scope, now=NOW, only=[other], previous=first)
    assert not failed.native_parents()[PARENT].complete
    assert failed.native_parents()[PARENT].children == {ref: "unknown"}
    assert not classify(failed, _judged()).parents_with_all_children_closed


def test_text_admission_is_not_trust_in_epic_order():
    raw = _raw(
        10,
        body=_index(("S1", 11, [])),
        nativeChildCount=1,
        author={"login": "outside"},
        authorAssociation="NONE",
        labels=[{"name": "ready-fr"}],
    )
    digest = content_digest(raw["title"], raw["body"], comments=(), pinned_authors=())
    forge = _forge(
        [raw],
        sub_issues={(REPO, 10): (_child(11, "closed"),)},
        comments={
            (REPO, 10): [
                {
                    "id": 8,
                    "body": admit_marker(digest),
                    "created_at": NOW.isoformat(),
                    "author": "operator",
                    "association": "OWNER",
                }
            ]
        },
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    assert stored_reason(facts.issues[0], facts.config_for(REPO), facts.viewer) is None
    assert not facts.epics
    assert facts.native_parents()[PARENT].children == {CHILD: "closed"}


@pytest.mark.parametrize("judged", [[], ["product#10"]])
@pytest.mark.parametrize(
    "change",
    [{"number": 17}, {"url": "https://github.com/elsewhere/product/issues/10"}, {"url": ""}],
)
def test_individual_index_requires_matching_identity_without_losing_native_child(judged, change):
    parent = _raw(10, "CLOSED", body=_index(("S1", 11, [])))
    forge = _forge(
        [_raw(11, nativeParent=PARENT)],
        closed={(REPO, 10): {**parent, **change}},
        sub_issues={(REPO, 10): (_child(11),)},
    )
    facts = collect_facts(forge, SCOPE, now=NOW, judged=judged)
    assert not facts.epics
    assert facts.native_parents()[PARENT].children == {CHILD: "open"}
    assert not facts.native_parents()[PARENT].complete


def test_ranked_closed_parent_is_bounded_and_closed_member_states_are_kept():
    raw = _raw(10, "CLOSED", body=_index(("S1", 11, [])), author={"login": "helper"})
    forge = _forge(
        [],
        closed={(REPO, 10): raw},
        associations={REPO: {10: "COLLABORATOR"}},
        sub_issues={(REPO, 10): (_child(11, "closed"),)},
    )
    facts = collect_facts(forge, SCOPE, now=NOW, ranked_epics=["product#10", "foreign#10"])
    assert _parent_calls(forge) == [(REPO, 10)]
    assert facts.native_parents()[PARENT].state == "closed"
    assert facts.native_parents()[PARENT].children == {CHILD: "closed"}
    assert PARENT in facts.epics


@pytest.mark.parametrize("state", ["CLOSED", "OPEN"])
def test_judged_parent_outside_open_window_uses_individual_association(state, monkeypatch):
    body = _index(("S1", 11, []), ("S2", 12, ["S1"]))
    parent = _raw(10, state, author={"login": "member"}, body=body)
    forge = _forge(
        [_raw(11, nativeParent=PARENT), _raw(12, nativeParent=PARENT)],
        closed={(REPO, 10): parent},
        sub_issues={(REPO, 10): (_child(11), _child(12))},
        associations={REPO: {}},
    )
    calls = []

    def association(*, repo, number):
        calls.append((repo, number))
        return "MEMBER"

    monkeypatch.setattr(forge, "issue_association", association)
    facts = collect_facts(forge, SCOPE, now=NOW, issue_limit=2, judged=["product#10"])
    judged = _judged(12, batches=[{"id": "later", "title": "Later", "ids": ["product#12"]}])
    assert calls == [(REPO, 10)]
    assert "team/product#12 needs team/product#11" in render_overview(facts, judged)
    assert classify(facts, judged).open_epics_without_feature == (
        [PARENT] if state == "OPEN" else []
    )


def test_failed_judged_child_view_prevents_settlement_and_legacy_zero_is_unreachable():
    class Unavailable(FakeForge):
        def view_issue(self, *, repo, number):
            raise ForgeError("unread")

    merged = _pr_closing(owner="team", name="product", number=10, pr_number=30)
    forge = Unavailable(
        issues={REPO: [_raw(10, nativeChildCount=1)]},
        prs={REPO: [{**merged, "state": "MERGED"}]},
        sub_issues={(REPO, 10): (_child(11, "closed"),)},
    )
    judged = _judged(0, 10, 11, schema=17)
    facts = collect_facts(forge, SCOPE, now=NOW, judged=judged.issues)
    check = classify(facts, judged)
    assert {u.key for u in check.unreachable} == {"product#0", "product#11"}
    assert not check.parents_with_all_children_closed and not check.settled
    assert not facts.native_parents()[PARENT].complete


@pytest.mark.parametrize("first,second", [("closed", "open"), ("open", "closed")])
def test_duplicate_in_fresh_list_retains_open_evidence_in_either_order(first, second):
    forge = _forge(
        [_raw(10, nativeChildCount=1)],
        sub_issues={(REPO, 10): (_child(11, first), _child(11, second))},
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    parent = facts.native_parents()[PARENT]
    assert not parent.complete and parent.children == {CHILD: "open"}


def test_fresh_null_backlink_and_disagreeing_owners_keep_positive_evidence():
    forge = _forge(
        [_raw(11, nativeParent=None), _raw(20, nativeChildCount=1)],
        closed={(REPO, 10): _raw(10, "CLOSED")},
        sub_issues={(REPO, 10): (_child(11, "closed"),), (REPO, 20): (_child(11),)},
    )
    facts = collect_facts(forge, SCOPE, now=NOW, ranked_epics=["product#10"])
    assert classify(facts, _judged()).closed_parents_with_open_children == {PARENT: [CHILD]}
    assert all(not native.complete for native in facts.native_parents().values())


@pytest.mark.parametrize("state", [None, "CLOSED"])
def test_detail_open_conflicts_with_missing_or_closed_parent_state(state, monkeypatch):
    forge = _forge(
        [_raw(11, nativeParent=PARENT)],
        closed={(REPO, 10): _raw(10, state)},
    )
    snapshot = NativeSnapshot(QualifiedIssue.parse(PARENT), IssueState.OPEN, (_child(11),))
    monkeypatch.setattr(forge, "list_sub_issues", lambda **kwargs: snapshot)
    facts = collect_facts(forge, SCOPE, now=NOW, judged=["product#10"])
    assert not facts.native_parents()[PARENT].complete
    assert not classify(facts, _judged()).closed_parents_with_open_children


def test_nested_parents_reconcile_bounded_views_then_follow_fresh_ancestor_reads():
    other = "team/other"
    scope = Scope.group([REPO, other])
    grand = f"{other}#20"
    forge = FakeForge(
        issues={REPO: [_raw(11, nativeParent=PARENT)], other: [_raw(20, nativeChildCount=1)]},
        prs={REPO: [], other: []},
        closed={(REPO, 10): _raw(10, "OPEN")},
        sub_issues={(REPO, 10): (_child(11),), (other, 20): (_child(10, "closed"),)},
    )
    first = collect_facts(forge, scope, now=NOW, issue_limit=1)
    assert not first.native_parents()[grand].complete
    assert first.native_parents()[grand].children == {PARENT: "open"}
    for state in ("closed", "open"):
        forge.sub_issues[(other, 20)] = (_child(10, state),)
        first, _ = collect_facts_counted(forge, scope, now=NOW, only=[other], previous=first)
        check = classify(first, _judged())
        assert first.native_parents()[PARENT].state == state
        assert check.closed_parents_with_open_children == (
            {PARENT: [CHILD]} if state == "closed" else {}
        )


@pytest.mark.parametrize("owed", [False, True])
def test_reactivated_child_and_cross_repo_pr_survive_parent_only_refresh(owed):
    other = "team/other"
    scope = Scope.group([REPO, other])
    merged = _pr_closing(owner="team", name="product", number=10, pr_number=30)
    active = {**merged, "number": 31, "state": "OPEN", "isDraft": False}

    class SeparateActive(FakeForge):
        def list_open_prs(self, *, repo, limit):
            return [active] if repo == other else []

    forge = SeparateActive(
        issues={REPO: [_raw(10, nativeChildCount=1)], other: []},
        prs={REPO: [{**merged, "state": "MERGED"}], other: []},
        closed={(other, 11): _raw(11, "CLOSED", labels=[{"name": "fr:owed"}] if owed else [])},
        sub_issues={(REPO, 10): (_child(11, "closed", other),)},
    )
    keys = ["other#11"]
    first = collect_facts(forge, scope, now=NOW, judged=keys)
    assert first.issues[0].stage == "merged"
    forge.sub_issues[(REPO, 10)] = (_child(11, repo=other),)
    fresh, _ = collect_facts_counted(
        forge, scope, now=NOW, only=[REPO], previous=first, judged=keys
    )
    assert fresh.issues[0].stage == "pr-ready"
    ranked = _judged(features=[{"rank": 1, "title": "Native", "epic": "product#10"}])
    assert [r.title for r in next_up(fresh, ranked)] == ([] if owed else ["Native"])


def test_oversize_issue_number_discards_index_not_native_evidence():
    body = _index(("S1", "9" * 4400, []), ("S2", 12, ["S1"]))
    forge = _forge(
        [_raw(10, nativeChildCount=1, body=body), _raw(12)],
        sub_issues={(REPO, 10): (_child(12),)},
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    assert not facts.epics and facts.native_parents()[PARENT].children == {f"{REPO}#12": "open"}


def test_fresh_parent_state_updates_the_carried_leaf_row_and_settlement_both_ways():
    other = "team/other"
    scope = Scope.group([REPO, other])
    judged = _judged(11)
    forge = FakeForge(
        issues={REPO: [], other: [_raw(20, nativeChildCount=1)]},
        prs={REPO: [], other: []},
        closed={(REPO, 11): _raw(11, "CLOSED", closedAt=NOW.isoformat())},
        sub_issues={(other, 20): (_child(11, "closed"),)},
    )
    previous = collect_facts(forge, scope, now=NOW, judged=judged.issues)
    for state, stage in (("open", "backlog"), ("closed", "closed")):
        forge.sub_issues[(other, 20)] = (_child(11, state),)
        previous, _ = collect_facts_counted(
            forge, scope, now=NOW, previous=previous, only=[other], judged=judged.issues
        )
        leaf = next(i for i in previous.issues if i.key == "product#11")
        assert leaf.state == state and leaf.closed_at is None
        assert classify(previous, judged).settled == ([leaf] if state == "closed" else [])
        page = render_issues(previous, judged)
        row = page.split('data-key="product#11"', 1)[1].split(">", 1)[0]
        assert f'data-f-stage="{stage}"' in row


def test_reopened_carried_parent_is_not_settled_by_its_old_issue_state():
    other = "team/other"
    scope = Scope.group([REPO, other])
    grand = f"{other}#20"
    merged = _pr_closing(owner="team", name="product", number=10, pr_number=30)
    forge = FakeForge(
        issues={REPO: [_raw(11, nativeParent=PARENT)], other: [_raw(20, nativeChildCount=1)]},
        prs={REPO: [{**merged, "state": "MERGED"}], other: []},
        closed={(REPO, 10): _raw(10, "CLOSED", nativeParent=grand, closedAt=NOW.isoformat())},
        sub_issues={(REPO, 10): (_child(11),), (other, 20): (_child(10, "closed"),)},
    )
    judged = _judged(10)
    first = collect_facts(forge, scope, now=NOW, judged=judged.issues)
    assert classify(first, judged).settled
    forge.sub_issues[(other, 20)] = (_child(10),)
    fresh, _ = collect_facts_counted(
        forge, scope, now=NOW, only=[other], previous=first, judged=judged.issues
    )
    parent = next(i for i in fresh.issues if i.key == "product#10")
    assert parent.state == "open" and parent.closed_at is None and parent.stage == "backlog"
    assert not classify(fresh, judged).settled
    page = render_issues(fresh, judged)
    assert 'data-f-stage="backlog"' in page.split('data-key="product#10"', 1)[1].split(">", 1)[0]


def test_ranked_parent_view_contributes_count_and_nested_backlink():
    forge = _forge(
        [],
        closed={
            (REPO, 10): _raw(10, nativeChildCount=2, nativeParent=f"{REPO}#20"),
            (REPO, 20): _raw(20, "CLOSED"),
        },
        sub_issues={(REPO, 10): (_child(11, "closed"),), (REPO, 20): (_child(10),)},
    )
    facts = collect_facts(forge, SCOPE, now=NOW, ranked_epics=["product#10"])
    checks = classify(facts, _judged())
    assert not facts.native_parents()[PARENT].complete
    assert not checks.parents_with_all_children_closed
    assert checks.closed_parents_with_open_children == {f"{REPO}#20": [PARENT]}
    assert _parent_calls(forge) == [(REPO, 10), (REPO, 20)]


def test_closed_child_with_fresh_reparenting_cannot_complete_old_group():
    other = "team/other"
    scope = Scope.group([REPO, other])
    new = f"{REPO}#20"
    forge = FakeForge(
        issues={
            REPO: [_raw(10, nativeChildCount=1), _raw(20)],
            other: [_raw(11, nativeParent=PARENT)],
        },
        prs={REPO: [], other: []},
        closed={(other, 11): _raw(11, "CLOSED", nativeParent=new)},
        sub_issues={(REPO, 10): (_child(11, repo=other),)},
    )
    first = collect_facts(forge, scope, now=NOW)
    forge.issues[other] = []
    fresh, _ = collect_facts_counted(
        forge, scope, now=NOW, previous=first, only=[other], judged=["other#11"]
    )
    assert not fresh.native_parents()[PARENT].complete
    assert not fresh.native_parents()[PARENT].children
    assert fresh.native_parents()[new].children == {f"{other}#11": "closed"}
    assert not classify(fresh, _judged()).parents_with_all_children_closed


@pytest.mark.parametrize("change", ["removed", "malformed", "untrusted"])
def test_new_judgement_cannot_reuse_a_carried_index_after_a_fresh_view(change):
    other = "team/other"
    scope = Scope.group([REPO, other])
    original = _index(("S1", 11, []), ("S2", 12, ["S1"]))
    forge = FakeForge(
        issues={REPO: [_raw(11, nativeParent=PARENT), _raw(12)], other: []},
        prs={REPO: [], other: []},
        closed={(REPO, 10): _raw(10, "CLOSED", body=original)},
        sub_issues={(REPO, 10): (_child(11),)},
    )
    first = collect_facts(forge, scope, now=NOW)
    judged = _judged(12, batches=[{"id": "later", "title": "Later", "ids": ["product#12"]}])
    assert PARENT in first.other_parents and "Epic order warning" in render_overview(first, judged)
    if change == "untrusted":
        forge.closed[(REPO, 10)] = _raw(
            10, "CLOSED", body=original, author={"login": "outside"}, authorAssociation="NONE"
        )
    else:
        body = "" if change == "removed" else "<!-- fr-epic:broken -->"
        forge.closed[(REPO, 10)] = _raw(10, "CLOSED", body=body)
    fresh, _ = collect_facts_counted(
        forge, scope, now=NOW, previous=first, only=[other], judged=["product#10"]
    )
    assert PARENT not in fresh.epics
    assert "Epic order warning" not in render_overview(fresh, judged)


def test_open_need_known_only_through_independently_viewed_parent_still_warns():
    body = _index(("S1", 11, []), ("S2", 12, ["S1"]))
    forge = _forge(
        [_raw(10, body=body), _raw(12), _raw(13, nativeParent=CHILD)],
        closed={(REPO, 11): _raw(11)},
        sub_issues={(REPO, 10): ForgeError("unavailable"), (REPO, 11): (_child(13),)},
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    judged = _judged(12, batches=[{"id": "later", "title": "Later", "ids": ["product#12"]}])
    assert CHILD in facts.other_parents
    assert "team/product#12 needs team/product#11" in render_overview(facts, judged)


def test_identical_issue_numbers_never_satisfy_another_repos_epic_need():
    other = "elsewhere/inventory"
    scope = Scope.group([REPO, other])
    forge = FakeForge(
        issues={
            REPO: [_raw(10, body=_index(("S1", 11, []), ("S2", 12, ["S1"]))), _raw(12)],
            other: [_raw(11)],
        },
        prs={REPO: [], other: []},
        sub_issues={(REPO, 10): (_child(11, "closed"), _child(12))},
    )
    facts = collect_facts(forge, scope, now=NOW)
    judgements = _judged(12, batches=[{"id": "later", "title": "Later", "ids": ["product#12"]}])
    assert not EpicRelationships(facts).batch_warnings(judgements.batches)


def test_fresh_parent_read_displaces_a_carried_parent_of_the_same_child():
    older, newer, child_repo = REPO, "team/another", "team/child"
    scope = Scope.group([older, newer, child_repo])
    forge = FakeForge(
        issues={
            older: [_raw(10, nativeChildCount=1)],
            newer: [_raw(10)],
            child_repo: [_raw(11, nativeParent=PARENT)],
        },
        prs={repo: [] for repo in scope.repos},
        sub_issues={(older, 10): (_child(11, repo=child_repo),)},
    )
    previous = collect_facts(forge, scope, now=NOW)
    forge.issues[newer][0]["nativeChildCount"] = 1
    forge.sub_issues[(newer, 10)] = (_child(11, repo=child_repo),)
    fresh, _ = collect_facts_counted(forge, scope, now=NOW, only=[newer], previous=previous)
    old_link, new_link = fresh.native_parents()[PARENT], fresh.native_parents()[f"{newer}#10"]
    assert not old_link.complete and not old_link.children
    assert new_link.complete and new_link.children == {f"{child_repo}#11": "open"}
    assert _parent_calls(forge) == [(older, 10), (newer, 10)]


def _counts(facts: Facts, judgements: Judgements) -> dict[str, str]:
    """Each Roadmap card's counts line and its text, by the card's title, where each repo's
    charts were read and hold none."""
    none = RepoCharts(Charts({}, {}, list, frozenset), "2026-12-30")
    charts = dict.fromkeys(facts.repos, none)
    page = render_roadmap(
        facts,
        judgements,
        found := initiatives(facts, judgements, charts),
        charts,
        lifecycles=(lc := workstreams(found, facts, charts)),
        links=dependencies(found, facts, charts, lc),
    )
    return {
        html.unescape(title): card
        for card in re.findall(r"<article .*?</article>", page, re.S)
        for title in re.findall(r"<h4>(.*?)</h4>", card)
    }


def _count_line(card: str) -> str:
    found = re.search(r'<span class="counts">(.*?)</span>', card)
    assert found, card
    return found[1]


def test_private_child_and_unknown_state_do_not_prove_completion():
    forge = _forge(
        [_raw(10, body=_index(), nativeChildCount=2), _raw(20, nativeChildCount=1)],
        sub_issues={
            (REPO, 10): (_child(11, "closed"), _child(11, "closed", "outside/private")),
            (REPO, 20): (_child(21, "unknown"),),
        },
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    native = facts.native_parents()
    assert native[PARENT].children == {CHILD: "closed"} and not native[PARENT].complete
    assert native[f"{REPO}#20"].children == {f"{REPO}#21": "unknown"}
    assert not classify(facts, _judged()).parents_with_all_children_closed
    assert "outside/private" not in json.dumps(facts.to_json())
    ranked = _judged(features=[{"rank": 1, "title": "Partial", "epic": "product#20"}])
    card = _counts(facts, ranked)["Partial"]
    assert "product#21" in card and _count_line(card) == "1 unknown"


def test_conflicting_fresh_state_keeps_positive_evidence_without_proving_closure():
    forge = _forge(
        [_raw(10, nativeChildCount=1), _raw(11, nativeParent=PARENT)],
        sub_issues={(REPO, 10): (_child(11, "closed"),)},
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    assert not facts.native_parents()[PARENT].complete
    assert facts.native_parents()[PARENT].children == {CHILD: "open"}


@pytest.mark.parametrize("legacy", ["0", "011"])
def test_noncanonical_legacy_keys_do_not_cover_a_real_prerequisite(legacy):
    body = _index(("S1", 11, []), ("S2", 12, ["S1"]))
    forge = _forge(
        [_raw(10, body=body), _raw(11), _raw(12)],
        sub_issues={(REPO, 10): (_child(11), _child(12))},
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    judged = _judged(
        legacy,
        12,
        schema=17,
        batches=[
            {"id": "early", "title": "Legacy", "ids": [f"product#{legacy}"]},
            {"id": "later", "title": "Real", "ids": ["product#12"], "after": ["early"]},
        ],
    )
    warning = "team/product#12 needs team/product#11 still open"
    assert warning in render_overview(facts, judged)
    board = build_board(facts, judged, {})
    assert warning in render_board(board, scope_args=(), rendered_at=NOW, refresh=0, notes=())


def test_trusted_unmet_need_changes_the_warning_only_not_the_board_or_driver_decision():
    judged = _judged(
        12,
        batches=[{"id": "later", "title": "Later", "ids": ["product#12"], "wave": 1}],
    )
    decisions = []
    for needs in ([], ["S1"]):
        body = _index(("S1", 11, []), ("S2", 12, needs))
        forge = _forge(
            [_raw(10, body=body), _raw(11), _raw(12)],
            sub_issues={(REPO, 10): (_child(11), _child(12))},
        )
        facts = collect_facts(forge, SCOPE, now=NOW)
        card = build_board(facts, judged, {}).card("later")
        assert bool(card.epic_warnings) == bool(needs)
        assert card.column == "proposed" and not card.blocked and card.hint == "dispatch next"
        actions = drive_pass(drive_snapshot(facts, judged)).actions
        assert [a.batch for a in actions if a.kind == "dispatch"] == ["later"]
        decisions.append((actions, card.readiness, card.wait))
    assert decisions[0] == decisions[1]


def test_ranked_groups_share_membership_and_open_batch_warnings():
    body = _index(("S1", 11, []), ("S2", 12, ["S1", "S3", "S4"]), ("S3", 13, []), ("S4", 14, []))
    forge = _forge(
        [
            _raw(10, nativeChildCount=5, body=body),
            _raw(11),
            _raw(12),
            _raw(13),
            _raw(15),
            _raw(16),
            _raw(20, body=_index(slug="empty")),
            _raw(22, body=_index(slug="unavailable")),
        ],
        sub_issues={
            (REPO, 10): tuple(_child(n, "closed" if n == 14 else "open") for n in range(11, 16)),
            (REPO, 20): (),
            (REPO, 22): ForgeError("failed"),
        },
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    judgements = _judged(
        11,
        12,
        13,
        16,
        features=[
            {"rank": 1, "title": "Native <epic>", "epic": "product#10"},
            {"rank": 2, "title": "Unavailable", "epic": "product#22"},
            {"rank": 3, "title": "Empty", "epic": "product#20"},
            {"rank": 4, "title": "Manual", "ids": ["product#16"]},
        ],
        batches=[
            {"id": "early", "title": "Early", "ids": ["product#11"], "wave": 1},
            {"id": "later", "title": "Later", "ids": ["product#12"], "wave": 2},
        ],
    )
    before = judgements.model_dump()
    assert 15 not in {i.number for i in classify(facts, judgements).unplaced}
    assert [row.title for row in next_up(facts, judgements) if row.kind == "feature"] == [
        "Native <epic>",
        "Manual",
    ]
    overview = render_overview(facts, judgements)
    cards = _counts(facts, judgements)
    assert "product#15" in cards["Native <epic>"]
    assert _count_line(cards["Native <epic>"]) == "1 closed, 4 open"
    assert _count_line(cards["Unavailable"]) == "child list not collected"
    assert 'class="pill prog-awaiting-design"' in cards["Empty"]
    assert "team/product#12 needs team/product#11, team/product#13 still open" in overview
    board = build_board(facts, judgements, {})
    assert (
        render_board(board, scope_args=(), rendered_at=NOW, refresh=0, notes=()).count(
            "Epic order warning"
        )
        == 1
    )
    later = judgements.batches[1].model_copy(update={"after": ["early"]})
    warnings = EpicRelationships(facts).batch_warnings([judgements.batches[0], later])
    assert [str(i) for i in warnings["later"][0].needs] == [f"{REPO}#13"]
    cancelled = later.model_copy(update={"events": [CancelEvent(kind="cancel", at=NOW)]})
    assert EpicRelationships(facts).batch_warnings([cancelled]) == {}
    assert judgements.model_dump() == before


@pytest.mark.parametrize(
    "visibility,error", [("private", PrivacyError), (None, VisibilityUnreadable)]
)
def test_epic_only_reference_cannot_leak_to_public_state(tmp_path, visibility, error):
    (tmp_path / "judgements.yaml").write_text(
        "schema: 18\nfeatures: [{rank: 1, title: Secret, epic: 'hidden#21'}]\n"
    )
    assert state_keys(tmp_path) == ["hidden#21"]

    class Client:
        def repo_visibility(self, repo):
            return "public" if repo == "team/state" else visibility

    with pytest.raises(error, match="team/hidden"):
        guard_state(
            tmp_path, scope=SCOPE, state_repo="team/state", client_for=lambda repo: Client()
        )


# --- relationships across charts in facts (spec 2026-12-batch-epic-relationships R10) -------


def _link(lid: str, source: str | None, binding: bool, *target: str | None) -> dict[str, Any]:
    epic, child, issue = (*target, None, None, None)[:3]
    return {"id": lid, "kind": "needs", "from": source, "binding": binding,
            "epic": epic, "child": child, "issue": issue}  # fmt: skip


def _linked(slug: str, rows: list[tuple[str, int]], links: list[dict[str, Any]]) -> str:
    payload: dict[str, Any] = {
        "slug": slug,
        "sub_features": [{"id": sid, "issue": f"#{n}", "needs": []} for sid, n in rows],
    }
    if links:
        payload["links"] = links
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    return f"\n<!-- fr-epic:{slug} -->\n<!-- fr-epic-data: {encoded} -->\n<!-- /fr-epic -->\n"


def _cross_chart_facts() -> Facts:
    """#10's S1 (#11) needs #21 in chart #20, and only suggests #22; S2 (#12) needs a chart
    with no issue; S3 (#13) needs a child of #20 that had no issue when #10 was published."""
    body = _linked(
        "example",
        [("S1", 11), ("S2", 12), ("S3", 13)],
        [
            _link("L1", "S1", True, "#20", "S1", "#21"),
            _link("L2", "S1", False, "#20", "S2", "#22"),
            _link("L3", "S2", True),
            _link("L4", "S3", True, "#20", "S2"),
        ],
    )
    forge = _forge(
        [
            _raw(10, nativeChildCount=3, body=body),
            *(_raw(n) for n in (11, 12, 13, 21, 22)),
            _raw(20, nativeChildCount=2, body=_linked("other", [("S1", 21), ("S2", 22)], [])),
        ],
        sub_issues={
            (REPO, 10): (_child(11), _child(12), _child(13)),
            (REPO, 20): (_child(21), _child(22)),
        },
    )
    return collect_facts(forge, SCOPE, now=NOW)


def test_facts_28_keep_an_index_s_links_and_older_facts_hold_none():
    doc = dict(scope=REPO, kind="repo", collected_at="2026-12-20", repos=[REPO], issues=[])
    index = {"slug": "example", "sub_features": [{"id": "S1", "issue": "#11", "needs": []}]}
    link = _link("L1", "S1", True, "#20", "S1", "#21")
    for schema in (26, 27):
        assert (
            Facts.model_validate({**doc, "schema": schema, "epics": {PARENT: index}})
            .epics[PARENT]
            .links
            == []
        )
        with pytest.raises(ValidationError, match="facts schema 28"):
            Facts.model_validate(
                {**doc, "schema": schema, "epics": {PARENT: {**index, "links": [link]}}}
            )
    facts = Facts.model_validate({**doc, "epics": {PARENT: {**index, "links": [link]}}})
    assert facts.to_json()["epics"][PARENT]["links"] == [link]
    assert Facts.model_validate(facts.to_json()) == facts
    assert Facts.model_validate({**doc, "epics": {PARENT: {**index, "links": []}}})
    with pytest.raises(ValidationError, match="no listed sub-feature"):
        Facts.model_validate(
            {**doc, "epics": {PARENT: {**index, "links": [{**link, "from": "S9"}]}}}
        )


def test_collection_keeps_the_links_of_an_index():
    facts = _cross_chart_facts()
    saved = Facts.model_validate(facts.to_json())
    assert [link.id for link in saved.epics[PARENT].links] == ["L1", "L2", "L3", "L4"]
    assert saved.epics[PARENT].links[0].from_ == "S1"
    assert saved.epics[f"{REPO}#20"].links == []


def test_the_order_warning_counts_an_open_prerequisite_in_another_chart():
    facts = _cross_chart_facts()
    later = {"id": "later", "title": "Later", "ids": ["product#11", "product#12", "product#13"]}
    overview = render_overview(facts, _judged(11, 12, 13, 21, batches=[later]))
    warning = overview.split("Epic order warning", 1)[1].split("</div>", 1)[0]
    assert "team/product#11 needs team/product#21 still open" in warning
    assert "#22" not in warning  # a suggestion never warns
    unjudged = "has a prerequisite in another chart that cannot be judged from the index"
    assert f"team/product#12 {unjudged}" in warning and f"team/product#13 {unjudged}" in warning
    early = {"id": "early", "title": "Early", "ids": ["product#21"]}
    judged = _judged(11, 12, 13, 21, batches=[early, {**later, "after": ["early"]}])
    warnings = EpicRelationships(facts).batch_warnings(judged.batches)["later"]
    assert [(str(w.member), w.needs, w.unjudged) for w in warnings] == [
        (f"{REPO}#12", (), True),
        (f"{REPO}#13", (), True),
    ]


def test_a_parent_published_before_the_split_awaits_design():
    forge = _forge(
        [
            _raw(30, body=_index(slug="empty")),
            _raw(31, body=_index(slug="unread")),
            _raw(32, body=_index(("S1", 33, ()), slug="split")),
        ],
        sub_issues={(REPO, 30): (), (REPO, 31): ForgeError("failed"), (REPO, 32): ()},
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    checks = EpicRelationships(facts).checks(_judged())
    assert f"{REPO}#30" in checks.open_epics_without_feature
    assert f"{REPO}#30" not in checks.parents_with_all_children_closed
    features = [
        {"rank": 1, "title": "Empty", "epic": "product#30"},
        {"rank": 2, "title": "Unread", "epic": "product#31"},
        {"rank": 3, "title": "Split", "epic": "product#32"},
    ]
    cards = _counts(facts, _judged(features=features))
    # its index lists a child whose link is gone and nobody collected: not awaiting design
    assert _count_line(cards["Split"]) == "1 unknown"
    assert 'class="pill prog-awaiting-design"' in cards["Empty"]
    assert _count_line(cards["Unread"]) == "child list not collected"


def test_a_prerequisite_in_another_chart_whose_state_is_unknown_cannot_be_judged():
    body = _linked("example", [("S1", 11)], [_link("L1", "S1", True, "#20", "S1", "#21")])
    forge = _forge(
        [
            _raw(10, nativeChildCount=1, body=body),
            _raw(11),
            _raw(20, nativeChildCount=1, body=_linked("other", [("S1", 21)], [])),
        ],
        sub_issues={(REPO, 10): (_child(11),), (REPO, 20): (_child(21, "unknown"),)},
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    judged = _judged(11, batches=[{"id": "later", "title": "Later", "ids": ["product#11"]}])
    warnings = EpicRelationships(facts).batch_warnings(judged.batches)
    assert [(str(w.member), w.needs, w.unjudged) for w in warnings.get("later", ())] == [
        (f"{REPO}#11", (), True)
    ]
    assert "or its issue's state cannot be read" in render_overview(facts, judged)
    first = {"id": "first", "title": "First", "ids": ["product#21"]}
    later = {"id": "later", "title": "Later", "ids": ["product#11"], "after": ["first"]}
    covered = _judged(11, 21, batches=[first, later])
    assert "later" not in EpicRelationships(facts).batch_warnings(covered.batches)


def test_a_closed_epic_with_no_child_does_not_await_design():
    forge = _forge(
        [_raw(30, body=_index(slug="open"))],
        closed={(REPO, 34): _raw(34, "CLOSED", body=_index(slug="closed"))},
        sub_issues={(REPO, 30): (), (REPO, 34): ()},
    )
    facts = collect_facts(forge, SCOPE, now=NOW, ranked_epics=["product#34"])
    features = [
        {"rank": 1, "title": "Open", "epic": "product#30"},
        {"rank": 2, "title": "Closed", "epic": "product#34"},
    ]
    cards = _counts(facts, _judged(features=features))
    assert 'class="pill prog-awaiting-design"' in cards["Open"]
    assert _count_line(cards["Closed"]) == "no issue and no sub-feature"
    assert 'data-f-progress="completed"' in cards["Closed"]


def test_the_order_warning_names_an_open_need_and_an_unjudged_one_of_one_child():
    warning = epic_order_warning(
        [UnmetNeed(QualifiedIssue(REPO, 11), (QualifiedIssue(REPO, 21),), True)]
    )
    assert "team/product#11 needs team/product#21 still open and has a prerequisite" in warning
    assert "cannot be judged from the index" in warning


# --- a ranked chart in check and collect (spec 2027-01-batch-roadmap-priority R20) -----------


def _published_epic() -> Facts:
    """Open epic #10, published as chart `example`, with open children #11 and #12."""
    forge = _forge(
        [_raw(10, nativeChildCount=2, body=_index(("S1", 11, []), ("S2", 12, []))),
         _raw(11), _raw(12)],
        sub_issues={(REPO, 10): (_child(11), _child(12))},
    )  # fmt: skip
    return collect_facts(forge, SCOPE, now=NOW)


@pytest.mark.parametrize(
    "entry",
    [{"epic": "product#10"}, {"chart": "product:example"}, {"ids": ["product#10"]}],
)
def test_check_counts_an_epic_ranked_by_issue_chart_or_only_id_and_places_its_issues(
    entry: dict[str, Any],
):
    facts = _published_epic()
    other = {"rank": 1, "title": "E", "ids": ["product#11"]}
    assert classify(facts, _judged(10, features=[other])).open_epics_without_feature == [PARENT]
    result = classify(facts, _judged(10, features=[{"rank": 1, "title": "E", **entry}]))
    assert result.open_epics_without_feature == []
    assert not {11, 12} & {i.number for i in result.unplaced}


def _collect_ranking(
    tmp_path: Path, monkeypatch, forge: FakeForge, chart: str, *, scope: Scope = SCOPE, **kw: Any
) -> list[str]:
    """Run `collect_into` over a ranking whose one entry names *chart*; the ranked epics it
    passed on."""
    from fr.commands import triage_cmd

    (tmp_path / "judgements.yaml").write_text(
        f"schema: 23\nfeatures:\n- {{rank: 1, title: E, chart: '{chart}'}}\n"
    )
    monkeypatch.setattr(triage_cmd, "make_forge", lambda: forge)
    monkeypatch.setattr(triage_cmd, "read_config_lenient", lambda *_: (None, ()), raising=False)
    passed: list[str] = []
    real = triage_cmd.collect_facts_counted

    def spy(*args: Any, **kwargs: Any) -> Any:
        passed.extend(kwargs["ranked_epics"])
        return real(*args, **kwargs)

    monkeypatch.setattr(triage_cmd, "collect_facts_counted", spy)
    triage_cmd.collect_into(scope, tmp_path, **kw)
    return passed


def test_collect_reads_an_epic_ranked_by_its_chart_also_once_it_is_closed(tmp_path, monkeypatch):
    (tmp_path / "facts.json").write_text(json.dumps(_published_epic().to_json()))
    closed = _raw(10, "CLOSED", body=_index(("S1", 11, []), ("S2", 12, [])))
    forge = _forge(
        [],
        closed={(REPO, 10): closed},
        sub_issues={(REPO, 10): (_child(11, "closed"), _child(12, "closed"))},
    )
    assert _collect_ranking(tmp_path, monkeypatch, forge, "product:example") == ["product#10"]
    facts = Facts.model_validate(json.loads((tmp_path / "facts.json").read_text()))
    assert facts.native_parents()[PARENT].state == "closed"
    assert PARENT in facts.epics


@pytest.mark.parametrize("chart", ["product:nowhere", "elsewhere:example"])
def test_collect_passes_nothing_on_for_a_chart_it_cannot_resolve(tmp_path, monkeypatch, chart):
    (tmp_path / "facts.json").write_text(json.dumps(_published_epic().to_json()))
    assert _collect_ranking(tmp_path, monkeypatch, _forge([]), chart) == []


def test_collect_passes_nothing_on_for_a_slug_two_indexes_carry(tmp_path, monkeypatch):
    twice = _forge([_raw(10, body=_index()), _raw(20, body=_index())],
                   sub_issues={(REPO, 10): (), (REPO, 20): ()})  # fmt: skip
    (tmp_path / "facts.json").write_text(json.dumps(collect_facts(twice, SCOPE, now=NOW).to_json()))
    assert _collect_ranking(tmp_path, monkeypatch, _forge([]), "product:example") == []


def test_one_failed_view_does_not_lose_a_closed_epic_ranked_by_its_chart(tmp_path, monkeypatch):
    (tmp_path / "facts.json").write_text(json.dumps(_published_epic().to_json()))
    closed = _raw(10, "CLOSED", body=_index(("S1", 11, []), ("S2", 12, [])))

    def forge(fails: bool) -> FakeForge:
        children = (_child(11, "closed"), _child(12, "closed"))
        fake = _forge([], closed={(REPO, 10): closed}, sub_issues={(REPO, 10): children})
        if fails:

            def view_issue(*, repo: str, number: int) -> dict[str, Any]:
                raise ForgeError("HTTP 502")

            fake.view_issue = view_issue  # type: ignore[method-assign]
        return fake

    def facts() -> Facts:
        return Facts.model_validate(json.loads((tmp_path / "facts.json").read_text()))

    for fails in (False, True, False, False):
        assert _collect_ranking(tmp_path, monkeypatch, forge(fails), "product:example") == [
            "product#10"
        ]
        assert PARENT in facts().epics
        if fails:
            native = facts().native_parents().get(PARENT)
            assert native is None or native.state == "unknown"
    assert facts().native_parents()[PARENT].state == "closed"


@pytest.mark.parametrize("read", [True, False])
def test_a_group_always_places_its_own_ids(read: bool):
    forge = _forge(
        [_raw(10, nativeChildCount=2, body=_index(("S1", 11, []), ("S2", 12, []))),
         _raw(11), _raw(12)],
        sub_issues={(REPO, 10): (_child(11), _child(12)) if read else ForgeError("failed")},
    )  # fmt: skip
    facts = collect_facts(forge, SCOPE, now=NOW)
    result = classify(facts, _judged(features=[{"rank": 1, "title": "G", "ids": ["product#10"]}]))
    unplaced = {i.number for i in result.unplaced}
    assert 10 not in unplaced
    if read:
        assert not {11, 12} & unplaced


def _listed_beside(child: str, listed: str) -> Facts:
    """Epic #10 whose complete native list is #11 (*child*), and whose index lists #12
    (*listed*) beside it."""
    states = ((11, child), (12, listed))
    forge = _forge(
        [_raw(10, nativeChildCount=1, body=_index(("S1", 11, []), ("S2", 12, []))),
         *(_raw(n) for n, s in states if s == "open")],
        closed={(REPO, n): _raw(n, "CLOSED") for n, s in states if s != "open"},
        sub_issues={(REPO, 10): (_child(11, child),)},
    )  # fmt: skip
    return collect_facts(forge, SCOPE, now=NOW, judged=["product#11", "product#12"])


def test_an_issue_the_index_lists_but_the_forge_does_not_stays_unplaced():
    facts = _listed_beside("closed", "open")
    result = classify(facts, _judged(features=[{"rank": 1, "title": "E", "epic": "product#10"}]))
    assert 12 in {i.number for i in result.unplaced}


def test_next_up_takes_tier_and_severity_from_the_native_children_only():
    facts = _listed_beside("open", "closed")
    judgements = Judgements.model_validate({
        "schema": JUDGEMENTS_SCHEMA,
        "tiers": [{"n": 1, "title": "First"}, {"n": 3, "title": "Third"}],
        "issues": {"product#11": {"tier": 3, "cx": "S", "severity": "low"},
                   "product#12": {"tier": 1, "cx": "S", "severity": "high"}},
        "features": [{"rank": 1, "title": "E", "epic": "product#10"}],
    })  # fmt: skip
    [row] = [r for r in next_up(facts, judgements) if r.kind == "feature"]
    assert (row.tier, row.severity) == (3, "low")


# ------------------------------------ collect and a chart no index names (lens review)


def _clone_with_chart(tmp_path: Path, issue: str | None) -> Path:
    """A clone of REPO whose fetched default branch holds the chart `example`, naming *issue*."""
    root = git_repo(tmp_path / "clone")
    head = f"fr_schema: 1\nissue: '{issue}'" if issue else "fr_schema: 1"
    write_epic(root, "example", EPIC.replace("fr_schema: 1", head))
    git(root, "add", "-A")
    git(root, "commit", "-qm", "charts")
    git(root, "remote", "add", "origin", f"https://github.com/{REPO}.git")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    return root


def _closed_example() -> FakeForge:
    return _forge([], closed={(REPO, 10): _raw(10, "CLOSED", body=_index(("S1", 11, [])))},
                  sub_issues={(REPO, 10): (_child(11, "closed"),)})  # fmt: skip


@pytest.mark.parametrize("driver", [False, True])
@pytest.mark.parametrize("scope", [SCOPE, Scope(kind="org", target="team")], ids=["repo", "org"])
def test_collect_resolves_a_ranked_chart_through_the_landed_chart_of_its_clone(
    tmp_path, monkeypatch, capsys, scope, driver
):
    root = _clone_with_chart(tmp_path, f"{REPO}#10")
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.chdir(tmp_path if driver else root)
    forge = _closed_example()
    forge.repos = [{"name": "product", "nameWithOwner": REPO}]
    calls: list[list[str]] = []
    real = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda a, *x, **k: calls.append(a) or real(a, *x, **k))
    passed = _collect_ranking(
        state, monkeypatch, forge, "product:example", scope=scope,
        **({"checkouts": {REPO: root}} if driver else {}),
    )  # fmt: skip
    assert passed == ["product#10"]
    facts = Facts.model_validate(json.loads((state / "facts.json").read_text()))
    assert facts.native_parents()[PARENT].state == "closed" and PARENT in facts.epics
    assert "product:example" not in capsys.readouterr().err
    assert not [c for c in calls if "fetch" in c]


def test_collect_says_which_ranked_chart_it_cannot_resolve_and_what_to_do(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    assert _collect_ranking(tmp_path, monkeypatch, _closed_example(), "product:example") == []
    err = " ".join(capsys.readouterr().err.split())
    assert err.count("product:example") == 1
    assert "no clone of it here" in err
    assert "in a clone of team/product" in err and 'epic: "product#<issue>"' in err


@pytest.mark.parametrize("clone", [False, True])
def test_a_ranked_chart_of_no_repo_of_the_scope_says_so_and_names_no_clone(
    tmp_path, monkeypatch, capsys, clone
):
    monkeypatch.chdir(_clone_with_chart(tmp_path, None) if clone else tmp_path)
    forge = _closed_example()
    forge.repos = [{"name": "product", "nameWithOwner": REPO}]
    state = tmp_path / "state"
    state.mkdir()
    org = Scope(kind="org", target="team")
    assert _collect_ranking(state, monkeypatch, forge, "prodct:example", scope=org) == []
    err = " ".join(capsys.readouterr().err.split())
    assert err.count("prodct:example") == 1
    assert "`prodct` names no repo of the scope" in err
    assert "team/prodct" not in err and "in a clone of" not in err


def test_a_first_collect_that_reads_the_open_epic_says_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    forge = _forge([_raw(10, body=_index(("S1", 11, [])))], sub_issues={(REPO, 10): (_child(11),)})
    assert _collect_ranking(tmp_path, monkeypatch, forge, "product:example") == []
    assert "product:example" not in capsys.readouterr().err


def test_collect_says_nothing_of_a_ranked_chart_that_has_no_issue_yet(
    tmp_path, monkeypatch, capsys
):
    root = _clone_with_chart(tmp_path, None)
    monkeypatch.chdir(root)
    assert _collect_ranking(tmp_path, monkeypatch, _forge([]), "product:example") == []
    assert "product:example" not in capsys.readouterr().err


def test_collect_reads_no_chart_when_the_previous_index_resolves_the_entry(tmp_path, monkeypatch):
    from fr.triage import charts

    (tmp_path / "facts.json").write_text(json.dumps(_published_epic().to_json()))

    def never(*_: Any) -> Any:
        raise AssertionError("charts were read")

    monkeypatch.setattr(charts, "read_charts", never)
    forge = _closed_example()
    assert _collect_ranking(tmp_path, monkeypatch, forge, "product:example") == ["product#10"]


@pytest.mark.parametrize("judged", [False, True])
@pytest.mark.parametrize(
    "change",
    [{"url": "https://github.com/other/elsewhere/issues/3"}, {"number": 17},
     {"url": f"https://github.com/{REPO}/pull/10", "body": ""}],
    ids=["transferred", "another-number", "a-pull-request"],
)  # fmt: skip
def test_an_epic_refused_for_its_identity_keeps_no_index(change: dict[str, Any], judged: bool):
    body = _index(("S1", 11, []), ("S2", 12, []))
    forge = _forge([], closed={(REPO, 10): {**_raw(10, "CLOSED", body=body), **change}},
                   pr_views={(REPO, 10): {"state": "MERGED"}})  # fmt: skip
    facts = collect_facts_counted(
        forge, SCOPE, now=NOW, ranked_epics=["product#10"], previous=_published_epic(),
        judged=["product#10"] if judged else [],
    )[0]  # fmt: skip
    assert facts.epics == {}


@pytest.mark.parametrize("judged", [False, True])
def test_an_epic_whose_view_failed_keeps_its_index(judged: bool):
    class Down(FakeForge):
        def view_issue(self, *, repo: str, number: int) -> dict[str, Any]:
            raise ForgeError("HTTP 502")

    facts = collect_facts_counted(
        Down(issues={REPO: []}, prs={REPO: []}), SCOPE, now=NOW,
        ranked_epics=["product#10"], previous=_published_epic(),
        judged=["product#10"] if judged else [],
    )[0]  # fmt: skip
    assert PARENT in facts.epics
