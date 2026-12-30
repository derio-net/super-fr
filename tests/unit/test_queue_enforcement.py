"""Is the merge queue enforced (spec 2026-12-batch-queue-delivery-evidence R1, §A).

The forge replies are `tests/fixtures/github_rest/queue_enforcement/`, captured live from this
repository (see that directory's README section); a case that weakens a fact changes one
field of a copy and says so.
"""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from fr import gh as _gh
from fr.gh import GhError
from fr.ghclient import GhClient, UnsupportedBatchOps, UnsupportedForgeOperation
from fr.queue_enforcement import unenforced
from fr.real_ghclient import RealGhClient
from fr.real_ghrestclient import RealGhRestClient
from fr.real_glabclient import RealGlabClient
from fr.real_teaclient import RealTeaClient
from fr.triage.model import QueueBlock

from tests.unit.fakes import FakeGhClient
from tests.unit.github_rest_support import FIXTURES, REPO, parse_api
from tests.unit.test_commit_checks import CHECKS, MomentGh, _by_name, _sha

CAPTURED = FIXTURES / "queue_enforcement"
RULES: list[dict[str, Any]] = json.loads((CAPTURED / "rules-main.json").read_text())
PROTECT, REQUIRE = 17365086, 27838472  # "protect main" (force-push), "require ci-ok"
RULESETS: dict[int, dict[str, Any]] = {
    i: json.loads((CAPTURED / f"ruleset-{i}.json").read_text()) for i in (PROTECT, REQUIRE)
}
ANNOTATED = 162815645434  # a ci-ok check run carrying one ci-lane notice
BLOCK = QueueBlock(ci="push", land="push")
GATES = ("ci-ok",)


def _forge(rules: Any = None, rulesets: dict[int, Any] | None = None) -> FakeGhClient:
    client = FakeGhClient()
    client.branch_rule_replies = {  # type: ignore[attr-defined]
        (REPO, "main"): copy.deepcopy(RULES) if rules is None else rules
    }
    for i, reply in (copy.deepcopy(RULESETS) if rulesets is None else rulesets).items():
        client.rulesets[REPO, i] = reply
    return client


def _ask(client: Any, **kw: Any) -> str | None:
    args: dict[str, Any] = dict(base="main", block=BLOCK, versioned=False, gates=GATES,
                                default="main")  # fmt: skip
    args.update(kw)
    return unenforced(client, REPO, **args)


def _forge_reads(client: FakeGhClient) -> list[str]:
    return [name for name, _ in client.calls if name in ("branch_rules", "ruleset")]


# ── the client port (P1.T2.S1) ─────────────────────────────────────────────


class _Routes:
    """A fake `gh` answering captured GETs by route; anything else fails the test."""

    def __init__(self, routes: dict[str, str]) -> None:
        self.routes, self.calls = routes, []  # type: ignore[var-annotated]

    def __call__(self, argv: list[str]) -> str:
        self.calls.append(list(argv))
        method, _header, route, _fields = parse_api(argv)
        assert method == "GET" and route in self.routes, argv
        return self.routes[route]


def _route_fake() -> _Routes:
    r = f"repos/{REPO}"
    return _Routes({
        f"{r}/rulesets/{REQUIRE}": (CAPTURED / f"ruleset-{REQUIRE}.json").read_text(),
        f"{r}/check-runs/{ANNOTATED}/annotations?per_page=100&page=1": (
            CAPTURED / f"annotations-{ANNOTATED}.json"
        ).read_text(),
    })  # fmt: skip


@pytest.fixture(params=["rest", "graphql"])
def github(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, _Routes]:
    fake = _route_fake()
    if request.param == "rest":
        return RealGhRestClient(run=fake), fake
    monkeypatch.setattr(_gh, "_run_gh", fake)
    return RealGhClient(), fake


def test_both_github_clients_read_a_ruleset(github: tuple[Any, _Routes]) -> None:
    client, fake = github
    reply = client.ruleset(REPO, REQUIRE)
    assert reply == RULESETS[REQUIRE]
    assert reply["bypass_actors"] == [] and reply["enforcement"] == "active"
    assert [parse_api(c)[2] for c in fake.calls] == [f"repos/{REPO}/rulesets/{REQUIRE}"]


def test_both_github_clients_read_every_annotation_of_a_check_run(
    github: tuple[Any, _Routes],
) -> None:
    client, _ = github
    notes = client.check_annotations(REPO, ANNOTATED)
    assert [(n["annotation_level"], n["title"]) for n in notes] == [("notice", "ci-lane")]


def test_annotations_are_read_page_by_page() -> None:
    page = json.loads((CAPTURED / f"annotations-{ANNOTATED}.json").read_text())
    r = f"repos/{REPO}/check-runs/{ANNOTATED}/annotations"
    fake = _Routes({f"{r}?per_page=100&page=1": json.dumps(page * 100),
                    f"{r}?per_page=100&page=2": json.dumps(page)})  # fmt: skip
    assert len(RealGhRestClient(run=fake).check_annotations(REPO, ANNOTATED)) == 101


@pytest.mark.parametrize("client", [RealGlabClient(), RealTeaClient()], ids=["glab", "tea"])
@pytest.mark.parametrize(
    ("op", "call"),
    [
        ("ruleset", lambda c: c.ruleset("o/r", 1)),
        ("check_annotations", lambda c: c.check_annotations("o/r", 1)),
    ],
)
def test_glab_and_tea_refuse_the_enforcement_reads(client: Any, op: str, call: Any) -> None:
    with pytest.raises(UnsupportedForgeOperation) as exc:
        call(client)
    assert exc.value.op == op


def test_both_reads_are_on_the_protocol() -> None:
    for name in ("ruleset", "check_annotations"):
        assert name in GhClient.__dict__, name

    class _Ops(UnsupportedBatchOps):
        backend = "gitlab"

    with pytest.raises(UnsupportedForgeOperation, match="ruleset"):
        _Ops().ruleset(REPO, 1)


def test_every_check_record_names_its_check_run() -> None:
    sha = _sha("green-head")
    records = _by_name(RealGhRestClient(run=MomentGh("green-head")).commit_checks(REPO, sha))
    runs = json.loads((CHECKS / "green-head" / "check-runs.json").read_text())["check_runs"]
    assert records["ci-ok"]["check_run_id"] == next(r["id"] for r in runs if r["name"] == "ci-ok")


def test_a_commit_status_names_no_check_run() -> None:
    status = json.loads((CHECKS / "green" / "status.json").read_text())
    status["statuses"] = [{"context": "legacy/build", "state": "success",
                           "target_url": "https://ci.example.invalid/1",
                           "created_at": "2026-10-08T12:00:00Z"}]  # fmt: skip
    client = RealGhRestClient(run=MomentGh("green", status=status))
    records = _by_name(client.commit_checks(REPO, _sha("green")))
    assert records["legacy/build"]["check_run_id"] == 0


def test_the_fake_answers_both_reads() -> None:
    client = _forge()
    client.annotations[REPO, 5] = [{"title": "fr-tested-merge"}]
    assert client.ruleset(REPO, PROTECT) == RULESETS[PROTECT]
    assert client.check_annotations(REPO, 5) == [{"title": "fr-tested-merge"}]
    assert client.check_annotations(REPO, 6) == []
    with pytest.raises(GhError, match="HTTP 404"):
        client.ruleset(REPO, 1)


# ── unenforced (P1.T2.S2) ──────────────────────────────────────────────────


def test_the_captured_repo_proves_the_queue_enforced() -> None:
    client = _forge()
    assert _ask(client) is None
    assert sorted(c["id"] for n, c in client.calls if n == "ruleset") == [PROTECT, REQUIRE]


@pytest.mark.parametrize(
    ("kw", "fact"),
    [
        ({"base": "release"}, "not the default branch main"),
        ({"default": ""}, "default branch"),
        ({"block": None}, "no `queue:` block"),
        ({"block": QueueBlock()}, "`queue.ci` is unset"),
        ({"block": QueueBlock(ci="none")}, "`queue.ci` is none"),
        ({"block": QueueBlock(ci="push", land="merge")}, "`queue.land: merge`"),
        ({"block": QueueBlock(ci="push", release="train")}, "refuses its configuration"),
    ],
    ids=[
        "other-target",
        "unread-default",
        "no-block",
        "ci-unset",
        "ci-none",
        "land-merge",
        "refused",
    ],  # fmt: skip
)
def test_a_configuration_fact_is_judged_before_any_forge_read(
    kw: dict[str, Any], fact: str
) -> None:
    client = _forge()
    why = _ask(client, **kw)
    assert why is not None and fact in why, why
    assert _forge_reads(client) == []


def _rules_with(change: Any) -> list[dict[str, Any]]:
    rules = copy.deepcopy(RULES)
    change(rules)
    return rules


def _strict(value: Any) -> Any:
    def change(rules: list[dict[str, Any]]) -> None:
        for r in rules:
            if r["type"] == "required_status_checks":
                r["parameters"]["strict_required_status_checks_policy"] = value

    return change


@pytest.mark.parametrize(
    ("rules", "fact"),
    [
        (
            _rules_with(lambda rs: rs.append({"type": "merge_queue", "ruleset_id": 1})),
            "forge merge queue",
        ),
        (
            _rules_with(
                lambda rs: rs.remove(next(r for r in rs if r["type"] == "non_fast_forward"))
            ),
            "force-pushes",
        ),
        (_rules_with(_strict(False)), "without the strict policy"),
        (_rules_with(_strict("true")), "malformed"),
        ({"type": "non_fast_forward"}, "malformed"),
        ([{"type": "non_fast_forward"}, "deletion"], "malformed"),
        (_rules_with(lambda rs: rs[1].pop("ruleset_id")), "malformed"),
        (_rules_with(lambda rs: rs[2].update(parameters=None)), "malformed"),
    ],
    ids=[
        "merge-queue",
        "no-force-push-block",
        "not-strict",
        "strict-not-bool",
        "not-a-list",
        "not-a-rule",
        "no-ruleset-id",
        "no-parameters",
    ],  # fmt: skip
)
def test_a_rules_fact_that_fails_is_named(rules: Any, fact: str) -> None:
    why = _ask(_forge(rules=rules))
    assert why is not None and fact in why, why


def test_a_gate_no_rule_requires_is_named() -> None:
    why = _ask(_forge(), gates=("ci-ok", "lint"))
    assert why == "no rule on main requires the gate check lint"


def test_a_gate_one_strict_rule_requires_is_enough() -> None:
    lax = copy.deepcopy(next(r for r in RULES if r["type"] == "required_status_checks"))
    lax["parameters"]["strict_required_status_checks_policy"] = False
    lax["ruleset_id"] = 4242
    # 4242 is never asked: a non-strict rule supplies nothing counted
    assert _ask(_forge(rules=[*copy.deepcopy(RULES), lax])) is None


def _ruleset_with(i: int, **fields: Any) -> dict[int, Any]:
    out = copy.deepcopy(RULESETS)
    out[i].update(fields)
    return out


@pytest.mark.parametrize(
    ("rulesets", "fact"),
    [
        (_ruleset_with(REQUIRE, enforcement="evaluate"), "is not active (enforcement: evaluate)"),
        (_ruleset_with(PROTECT, enforcement="disabled"), "is not active"),
        (
            _ruleset_with(
                REQUIRE,
                bypass_actors=[
                    {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}
                ],
            ),  # fmt: skip
            "lets 1 actor(s) bypass it",
        ),
        (_ruleset_with(REQUIRE, bypass_actors=None), "malformed"),
        ({PROTECT: RULESETS[PROTECT], REQUIRE: ["not", "a", "ruleset"]}, "malformed"),
        ({PROTECT: RULESETS[PROTECT]}, "HTTP 404"),
    ],
    ids=["evaluate", "disabled", "bypass", "bypass-malformed", "reply-malformed", "404"],
)
def test_a_ruleset_fact_that_fails_is_named(rulesets: dict[int, Any], fact: str) -> None:
    why = _ask(_forge(rulesets=rulesets))
    assert why is not None and fact in why, why


def test_a_hidden_bypass_list_is_unproven() -> None:
    # GitHub leaves `bypass_actors` out for a token that may not see it.
    hidden = copy.deepcopy(RULESETS)
    del hidden[REQUIRE]["bypass_actors"]
    why = _ask(_forge(rulesets=hidden))
    assert why is not None and "bypass list is hidden" in why and str(REQUIRE) in why


def test_a_bypass_list_on_a_ruleset_that_supplies_no_counted_rule_changes_nothing() -> None:
    rules = [*copy.deepcopy(RULES), {"type": "deletion", "ruleset_id": 777}]
    rulesets = {**copy.deepcopy(RULESETS), 777: dict(RULESETS[PROTECT], id=777,
                                                     bypass_actors=[{"actor_id": 1}])}  # fmt: skip
    client = _forge(rules=rules, rulesets=rulesets)
    assert _ask(client) is None
    assert 777 not in [c["id"] for n, c in client.calls if n == "ruleset"]


def test_a_bypass_on_a_second_strict_ruleset_is_named() -> None:
    # DERIVED: a second ruleset requires ci-ok strictly too, and someone may bypass it
    again = copy.deepcopy(next(r for r in RULES if r["type"] == "required_status_checks"))
    again["ruleset_id"] = 4242
    rulesets = {**copy.deepcopy(RULESETS), 4242: dict(RULESETS[REQUIRE], id=4242,
                                                      bypass_actors=[{"actor_id": 5}])}  # fmt: skip
    why = _ask(_forge(rules=[*copy.deepcopy(RULES), again], rulesets=rulesets))
    assert why is not None and "4242" in why and "bypass" in why, why


@pytest.mark.parametrize(
    ("where", "fact"),
    [("branch_rules", "target's rules is malformed"), ("ruleset", "is malformed")],
)
def test_a_reply_that_is_not_json_is_malformed(where: str, fact: str) -> None:
    client = _forge()
    setattr(client, where, lambda *a, **k: json.loads("<html>"))
    why = _ask(client)
    assert why is not None and fact in why, why


def test_a_forge_that_cannot_read_rules_answers_a_reason() -> None:
    client = _forge(rules=UnsupportedForgeOperation("branch_rules", "gitlab"))
    assert _ask(client) == "the gitlab forge cannot show main's rules"


def test_the_free_plan_403_is_a_reason() -> None:
    err = json.loads((FIXTURES / "rules" / "free-plan.error.json").read_text())
    refusal = GhError(err["stderr"].strip(), stderr=err["stderr"], returncode=err["exit"])
    why = _ask(_forge(rules=refusal))
    assert why is not None and "free plan" in why


@pytest.mark.parametrize("where", ["rules", "ruleset"])
def test_any_other_forge_error_propagates(where: str) -> None:
    outage = GhError("HTTP 502: Bad Gateway", stderr="gh: HTTP 502")
    if where == "rules":
        client = _forge(rules=outage)
    else:
        client = _forge(rulesets={**copy.deepcopy(RULESETS), REQUIRE: outage})
    with pytest.raises(GhError, match="502"):
        _ask(client)
