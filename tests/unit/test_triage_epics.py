"""Native relationship facts and the separate author-trusted epic projection."""

import base64
import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from fr.ghclient import UnsupportedForgeOperation
from fr.issue_relations import ChildState, IssueState, QualifiedIssue
from fr.triage.admit import admit_marker, content_digest
from fr.triage.batch import save_batches
from fr.triage.check import classify
from fr.triage.collect import collect_facts, collect_facts_counted
from fr.triage.epics import EpicRelationships
from fr.triage.errors import ForgeError
from fr.triage.intake import stored_reason
from fr.triage.kanban import build_board
from fr.triage.kanban_render import render_board
from fr.triage.model import (
    FACTS_SCHEMA,
    JUDGEMENTS_SCHEMA,
    CancelEvent,
    Facts,
    Judgements,
    Scope,
    load_judgements,
)
from fr.triage.privacy import PrivacyError, VisibilityUnreadable, guard_state, state_keys
from fr.triage.render import render_backlog, render_issues
from fr.triage.views import next_up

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
    "epic", [{"epic": "product/10"}, {"epic": "product#10", "ids": []}, {"epic": None}]
)
def test_invalid_epic_feature_keys(epic):
    with pytest.raises(ValidationError):
        Judgements.model_validate(
            {"schema": JUDGEMENTS_SCHEMA, "features": [{"rank": 1, "title": "E", **epic}]}
        )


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


def _index(*rows: tuple[str, int | None, list[str]]) -> str:
    payload = {
        "slug": "example",
        "sub_features": [
            {"id": sid, "issue": f"#{number}" if number is not None else None, "needs": needs}
            for sid, number, needs in rows
        ],
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    return f"\n<!-- fr-epic:example -->\n<!-- fr-epic-data: {encoded} -->\n<!-- /fr-epic -->\n"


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
        assert row and f'data-stage="{issue.stage}"' in row[0]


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


def test_conflicting_fresh_state_keeps_positive_evidence_without_proving_closure():
    forge = _forge(
        [_raw(10, nativeChildCount=1), _raw(11, nativeParent=PARENT)],
        sub_issues={(REPO, 10): (_child(11, "closed"),)},
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    assert not facts.native_parents()[PARENT].complete
    assert facts.native_parents()[PARENT].children == {CHILD: "open"}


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
            _raw(20, body=_index()),
            _raw(22, body=_index()),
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
    backlog = render_backlog(facts, judgements)
    issues = render_issues(facts, judgements)
    native = issues.split('data-feature="Native &lt;epic&gt;"', 1)[1].split("</tr>", 1)[0]
    assert "product#15" in native and "4 open" in native
    assert (
        "epic not collected"
        in issues.split('data-feature="Unavailable"', 1)[1].split("</tr>", 1)[0]
    )
    assert "0 open" in issues.split('data-feature="Empty"', 1)[1].split("</tr>", 1)[0]
    assert "team/product#12 needs team/product#11, team/product#13 still open" in backlog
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
