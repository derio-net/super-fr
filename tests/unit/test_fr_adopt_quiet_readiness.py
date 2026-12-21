"""The org inventory's readiness answers (gh#2158, gh#2159), offline with synthetic forge
answers: retained release slots of completed trains, GitHub's plan notice on branch rules,
histories with no common ancestor, and empty or unreadable default trees."""

from __future__ import annotations

import json
from pathlib import Path
from runpy import run_path
from typing import Any

import pytest
from fr.real_ghrestclient import FREE_PLAN_RULESETS_NOTICE
from fr.triage.model import parse_judgements
from fr.triage.move_blockers import superseded_slots

from tests.unit.fixtures.adopt_quiet.offline import heads, oid
from tests.unit.test_fr_adopt_quiet import SCRIPT, A, effects, invoke, line, proof, rollout

pytestmark = pytest.mark.own_artifacts

SID = "s-0123abcd"
SLOTS = {f"fr-queue/{SID}/slot-{k}": {"version": f"release-{k}"} for k in (1, 2, 3)}
TIP = {b: oid(b + json.dumps(t, sort_keys=True)) for b, t in SLOTS.items()}
SLOT1, SLOT2, SLOT3 = SLOTS
STATE = "fr-triage/" + SID


def sha(c: str) -> str:
    return c * 40


C1, C2, C3 = sha("1"), sha("2"), sha("3")  # the first train's combinations
R3 = sha("c")  # the release its last slot landed
LATER = [(sha(str(4 + i)), sha("d") if i == 1 else sha("e"), 4 + i) for i in range(2)]


def op(n: int) -> dict[str, Any]:
    return {"pr": n, "kind": "operator"}


class Clock:
    def __init__(self) -> None:
        self.n = 0

    def __call__(self) -> str:
        self.n += 1
        return f"2026-01-01T00:{self.n // 60:02d}:{self.n % 60:02d}+00:00"


def built(at: Clock, slot: int, combo: str, release: str, n: int) -> dict[str, Any]:
    return {
        "kind": "queue_built",
        "at": at(),
        "slot": slot,
        "sha": combo,
        "entry": op(n),
        "head": sha("f"),
        "patch_id": "",
        "base": sha("0"),
        "release": {"sha": release, "kind": "rc", "version": f"11.0.0-rc.{n}"},
    }


def trains(*, tamper: str = "", tail: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """A three-slot release train that landed its last slot, then two one-slot trains."""
    at = Clock()
    events = [
        {"kind": "train_open", "at": at(), "base": sha("0"), "members": [op(1), op(2), op(3)]},
        built(at, 1, C1, sha("a"), 1),
        built(at, 2, C2, sha("9") if tamper == "release" else TIP[SLOT2], 2),
        built(at, 3, C3, R3, 3),
        {
            "kind": "queue_land",
            "at": at(),
            "main": R3,
            "entries": [op(1), op(3)] if tamper == "unlanded" else [op(1), op(2), op(3)],
        },
        {"kind": "train_end", "at": at()},
    ]
    for combo, release, n in LATER:
        events += [
            {"kind": "train_open", "at": at(), "base": R3, "members": [op(n)]},
            built(at, 1, combo, release, n),
            {"kind": "queue_land", "at": at(), "main": release, "entries": [op(n)]},
            {"kind": "train_end", "at": at()},
        ]
    for event in tail or []:
        events.append({**event, "at": at()})
    return events


def judgements(repo: str, events: list[dict[str, Any]]) -> str:
    record = {"repo": repo, "scope": SID, "base": sha("0"), "events": events}
    return json.dumps(
        {"schema": 17, "tiers": [{"n": 1, "title": "now"}], "issues": {}, "queues": [record]}
    )


def release_commit(tip: str, combo: str, version: str, *, mark: bool = True) -> dict[str, Any]:
    trailer = "fr-queue-v1: " + json.dumps(
        {"previous": combo, "only": False}, separators=(",", ":")
    )
    message = f"release: v{version}\n\n" + (trailer + "\n" if mark else "")
    return {"sha": tip, "parents": [{"sha": combo}], "commit": {"message": message}}


def slot_world(repo: str, *, events=None, ahead: int = 1, paths=("pyproject.toml",), mark=True):
    """*repo* quiet and protected, slot 2 the first train's retained release on the forge."""
    row: dict[str, Any] = {
        "quiet": True,
        "branches": {**SLOTS, STATE: {"judgements.yaml": judgements(repo, events or trains())}},
        "idle": [SLOT1, SLOT3],
    }
    main = heads(row)["main"]
    slot = release_commit(TIP[SLOT2], C2, "11.0.0-rc.2", mark=mark)
    row["compares"] = {
        f"{main}...{TIP[SLOT2]}": {
            "status": "diverged",
            "ahead_by": ahead,
            "behind_by": 7,
            "total_commits": ahead,
            "commits": [slot] * ahead,
            "merge_base_commit": {"sha": C2},
            "files": [{"filename": p, "status": "modified"} for p in paths],
        },
        f"{R3}...{main}": {"status": "ahead"},
        f"{C3}...{R3}": {
            "status": "ahead",
            "ahead_by": 1,
            "total_commits": 1,
            "commits": [release_commit(R3, C3, "11.0.0-rc.3")],
            "files": [
                {"filename": "pyproject.toml", "status": "modified"},
                {"filename": "CHANGELOG.md", "status": "modified"},
            ],
        },
    }
    return row


def test_a_completed_train_with_later_one_slot_trains_is_ready(tmp_path: Path) -> None:
    (tmp_path / "forge.json").write_text(json.dumps({A: slot_world(A)}))
    result = invoke(tmp_path, "example-one")
    assert result.returncode == 0, result.stdout
    assert line(result.stdout, A) == f"{A} quiet without-app"
    redacted = invoke(tmp_path, "--redacted", "example-one")
    assert redacted.returncode == 0, redacted.stdout
    assert "listed=1 unreadable=0 quiet=1 blocked=0" in proof(redacted)
    assert list(tmp_path.iterdir()) == [tmp_path / "forge.json"]


def test_slots_without_full_evidence_stay_held(tmp_path: Path) -> None:
    reopened = {"kind": "train_open", "base": sha("e"), "members": [op(9)]}
    reused = built(Clock(), 2, sha("8"), sha("7"), 9)
    lost = {"kind": "queue_slot_lost", "slot": 2, "sha": sha("6"), "found": TIP[SLOT2]}
    held = {
        "active": slot_world("example-one/active", events=trains(tail=[reopened])),
        "reused": slot_world(
            "example-one/reused",
            events=trains(tail=[reopened, reused, {"kind": "train_end"}]),
        ),
        "lost": slot_world("example-one/lost", events=trains(tail=[lost])),
        "unknown-tip": slot_world("example-one/unknown-tip", events=trains(tamper="release")),
        "unlanded": slot_world("example-one/unlanded", events=trains(tamper="unlanded")),
        "product-commit": slot_world("example-one/product-commit", ahead=2),
        "product-path": slot_world("example-one/product-path", paths=("pyproject.toml", "src/x")),
        "unmarked": slot_world("example-one/unmarked", mark=False),
    }
    world = {f"example-one/{k}": v for k, v in held.items()}
    unreadable = slot_world("example-one/state")
    unreadable["branches"][STATE] = {"judgements.yaml": "schema: 999"}
    world["example-one/state"] = unreadable
    (tmp_path / "forge.json").write_text(json.dumps(world))
    result = invoke(tmp_path, "example-one")
    assert result.returncode == 1
    for name in [*held, "state"]:
        assert f"queue:'{SLOT2}'" in line(result.stdout, "example-one/" + name), name
        assert SLOT1 not in line(result.stdout, "example-one/" + name)
    redacted = invoke(tmp_path, "--redacted", "example-one")
    assert f"blocked={len(held) + 1}" in proof(redacted)


@pytest.mark.parametrize("agrees", [True, False])
def test_every_state_copy_must_make_the_same_claim(tmp_path: Path, agrees: bool) -> None:
    copy = judgements(A if agrees else "example-two/other", trains())
    world = {
        A: slot_world(A),
        "example-two/state": {"branches": {STATE: {"judgements.yaml": copy}}},
    }
    (tmp_path / "forge.json").write_text(json.dumps(world))
    scope = tmp_path / ".cache/fr/triage/example-one"
    scope.mkdir(parents=True)
    (scope / "scope-durable.yaml").write_text("state_repo: example-two/state\n")
    result = invoke(tmp_path, "--redacted", "example-one")
    assert result.returncode == int(not agrees)
    assert f"blocked={int(not agrees)}" in proof(result)


def test_an_unreadable_repo_still_fails_the_preview_beside_a_ready_one(tmp_path: Path) -> None:
    world = {A: slot_world(A), "example-one/b": {"unreadable": True}}
    (tmp_path / "forge.json").write_text(json.dumps(world))
    result = invoke(tmp_path, "--redacted", "example-one")
    assert result.returncode == 1 and "unreadable=1 quiet=1 blocked=0" in proof(result)


def test_the_reader_claims_a_slot_only_from_its_own_last_use() -> None:
    def claim(events: list[dict[str, Any]], slots=None) -> dict[str, Any]:
        state = parse_judgements(json.loads(judgements("o/r", events)), Path("j.yaml"))
        return superseded_slots(state, "O/R", SID, slots or {SLOT2: TIP[SLOT2]})

    assert claim(trains())[SLOT2] == {
        "combo": C2,
        "version": "11.0.0-rc.2",
        "landed": R3,
        "landed_combo": C3,
    }
    release_only = {
        "kind": "release_train",
        "base": sha("e"),
        "slot": 2,
        "release": {"sha": sha("5"), "kind": "final", "version": "11.0.0"},
    }
    outside = built(Clock(), 3, sha("8"), sha("7"), 9)
    for tail in ([release_only, {"kind": "train_end"}], [outside]):
        assert claim(trains(tail=tail)) == {}
    assert claim(trains(), {"fr-queue/s-00000000/slot-2": TIP[SLOT2]}) == {}
    assert claim(trains(), {SLOT2: "not-a-sha"}) == {}


def plan_world(**row: Any) -> dict[str, Any]:
    return {"dotcom": True, **row}


def test_the_plan_notice_is_no_protection_and_no_failure(tmp_path: Path) -> None:
    fr_config = {"rules/branches/fr-config": "plan"}
    both = {"rules/branches/main": "plan", "branches/main/protection": "plan"}
    world = {
        "example-one/quiet": plan_world(quiet=True, fail=fr_config),
        "example-one/init": plan_world(fail=both),
        "example-one/reviews": plan_world(fail={"rules/branches/main": "plan"}, classic_reviews=1),
        "example-one/protected": plan_world(fail=both, main_protected=True),
        "example-one/elsewhere": {"quiet": True, "fail": fr_config},
        "example-one/public": plan_world(quiet=True, public=True, fail=fr_config),
        "example-one/variant": plan_world(
            quiet=True, fail={"rules/branches/fr-config": "plan-variant"}
        ),
    }
    (tmp_path / "forge.json").write_text(json.dumps(world))
    out = invoke(tmp_path, "example-one").stdout
    assert line(out, "example-one/quiet").endswith(
        "quiet without-app missing-rule rules-plan:['fr-config']"
    )
    assert "rules-plan:['main'] protection-plan:['main']" in line(out, "example-one/init")
    assert "review-required" not in line(out, "example-one/init")
    assert "review-required" in line(out, "example-one/reviews")
    assert line(out, "example-one/reviews").endswith(" rules-plan:['main']")
    for name in ("elsewhere", "public", "variant"):
        assert line(out, "example-one/" + name).endswith(" unreadable forbidden"), name
    assert line(out, "example-one/protected").endswith(" unreadable")
    redacted = invoke(tmp_path, "--redacted", "example-one")
    assert "unreadable=4 quiet=1 blocked=0" in proof(redacted)
    assert "missing-rule rules-plan" in redacted.stdout


def test_a_plan_limited_repo_is_refused_before_any_write(tmp_path: Path) -> None:
    quiet = "example-one/quiet"
    fresh = "example-one/fresh"
    world = {
        quiet: plan_world(quiet=True, fail={"rules/branches/fr-config": "plan"}),
        fresh: plan_world(fail={"rules/branches/main": "plan"}),
    }
    (tmp_path / "forge.json").write_text(json.dumps(world))
    trust = f"{quiet}={heads({'quiet': True})['fr-config']}"
    result = rollout(tmp_path, [quiet, fresh], "--trust-fr-config", trust)
    assert result.returncode == 1 and "pending=2" in proof(result)
    statuses = [row.split()[1] for row in result.stdout.splitlines() if len(row.split()) == 2]
    assert statuses == ["rules-plan", "rules-plan"], result.stdout
    assert not effects(tmp_path)


@pytest.mark.parametrize(
    ("kind", "code"),
    [
        ("sso", "sso"),
        ("rate", "rate-limited"),
        ("secondary", "rate-limited"),
        ("forbidden", "forbidden"),
        ("notfound", "not-found"),
    ],
)
def test_other_refusals_name_their_fixed_code(tmp_path: Path, kind: str, code: str) -> None:
    world = {
        "example-one/rules": plan_world(quiet=True, fail={"rules/branches/fr-config": kind}),
        "example-one/pulls": {"fail": {"pulls": kind}},
    }
    (tmp_path / "forge.json").write_text(json.dumps(world))
    result = invoke(tmp_path, "--redacted", "example-one")
    assert result.returncode == 1 and "unreadable=2" in proof(result)
    assert result.stdout.count(f" unreadable {code}\n") == 2


def test_unrelated_histories_hold_and_other_compare_failures_stay_unreadable(
    tmp_path: Path,
) -> None:
    branches = {"feature/private": {"a": "b"}}
    world = {
        "example-one/unrelated": {
            "branches": branches,
            "fail": {"compare:feature/private": "unrelated"},
        },
        "example-one/missing": {
            "branches": branches,
            "fail": {"compare:feature/private": "notfound"},
        },
        "example-one/slot": {
            "quiet": True,
            "branches": {SLOT2: {}},
            "fail": {"compare:" + SLOT2: "unrelated"},
        },
    }
    (tmp_path / "forge.json").write_text(json.dumps(world))
    out = invoke(tmp_path, "example-one").stdout
    assert "blocked unrelated-history:'feature/private'" in line(out, "example-one/unrelated")
    assert line(out, "example-one/missing").endswith(" unreadable not-found")
    assert f"blocked unrelated-history:'{SLOT2}'" in line(out, "example-one/slot")
    redacted = invoke(tmp_path, "--redacted", "example-one")
    assert redacted.returncode == 1 and "unreadable=1 quiet=1 blocked=2" in proof(redacted)


def test_only_github_saying_empty_excludes_a_repository(tmp_path: Path) -> None:
    world = {
        "example-one/empty": {"empty": True, "size": 0},
        "example-one/unproven": {"empty": True, "size": 0, "fail": {"commits": "notfound"}},
        "example-one/commits": {"empty": True},
        "example-one/no-tree": {"size": 0, "fail": {"tree:main": "notfound"}},
        "example-one/denied-tree": {"size": 0, "fail": {"tree:main": "forbidden"}},
    }
    world["example-one/empty"]["fail"] = {"commits": "empty"}
    (tmp_path / "forge.json").write_text(json.dumps(world))
    out = invoke(tmp_path, "example-one").stdout
    assert "example-one/empty " not in out
    assert line(out, "example-one/unproven").endswith(" unreadable not-found")
    assert line(out, "example-one/commits").endswith(" unreadable default-missing")
    assert line(out, "example-one/no-tree").endswith(" unreadable tree-missing")
    assert line(out, "example-one/denied-tree").endswith(" unreadable forbidden")
    redacted = invoke(tmp_path, "--redacted", "example-one")
    assert redacted.returncode == 1 and "listed=4 unreadable=4" in proof(redacted)


def test_the_plan_notice_is_the_one_fr_reads() -> None:
    script = run_path(str(SCRIPT), run_name="fr_adopt_quiet")
    assert script["FREE_PLAN"] == FREE_PLAN_RULESETS_NOTICE + " to enable this feature."
