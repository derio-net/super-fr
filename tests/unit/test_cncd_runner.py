"""Unit tests for `fr_cncd.runner.CncdRunner` — config + the non-HTTP
protocol methods (cnc-fr spec 2026-07-02, §3.5).

Config comes from the environment: `CNCD_URL` is the base URL of
the cncd server (explicit `base_url=` wins), `CNCD_SLOT_BUDGET`
optionally caps per-tick dispatches. `preflight(items)` fails every
eligible phase cleanly when unset.

Dedup is deliberately server-side: cncd's ingest is idempotent by
content hash (spec §3.3), so `existing_dispatches(items)` is honestly empty
and a re-POST after a lost GH synced-stamp is a no-op, not a duplicate.

**v2 (2026-08-14 workflow-shapes spec §4.D).** `preflight` takes the
tick's `items` (config-only here — cncd's preflight never inspects
them, unlike VK's title-to-id dedup mapping); `can_dispatch(item)`
replaces `can_dispatch_repo(repo)`; `dedup_key` is gone (identity lives
on `WorkItem.id`, and cncd never used its own dedup_key for anything —
dedup is server-side).
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _clean_cncd_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CNCD_URL", raising=False)
    monkeypatch.delenv("CNCD_SLOT_BUDGET", raising=False)


def _item(repo: str = "agentic-stoa/cnc-demo", issue_number: int = 42):
    """A minimal phase-unit WorkItem — enough for `can_dispatch`."""
    from fr_dispatch.work_item import WorkItem, item_id, parent_id

    iid = item_id(repo, "some-spec", "some-plan", phase=1)
    return WorkItem(
        id=iid,
        unit="phase",
        workflow="fr-goal",
        repo=repo,
        parent=parent_id(iid),
        inputs=(),
        payload={"issue_number": issue_number},
        tracking=f"https://github.com/{repo}/issues/{issue_number}",
    )


def test_discovered_quiet_payload_survives_without_a_checkout_of_fr(tmp_path, monkeypatch):
    from fr_cncd.runner import build_ingest_payload
    from fr_dispatch import discover_plans
    from fr_dispatch.item_graph import build_items

    from tests.unit.dispatch_pins import authorize_all
    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import FIRST, PHASE_SHAPE, quiet_inputs

    work, author = quiet_inputs(tmp_path)
    monkeypatch.setenv("FR_REPOS_DIR", str(work.parent))
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    for n in (1, 2):
        gh.add_issue("example/work", n, labels={"fr:ready"})
    plans = discover_plans("example/work", gh, runner="cncd")
    plan = next(p for p in plans if p.meta.plan == "old-plan")
    assert plan.pinned is not None
    assert not plan.dir.exists()
    directory = author / FIRST / "plans/job"
    expected = {p.name: p.read_bytes().decode() for p in directory.iterdir()}
    (directory / "01.yaml").write_text("unpublished")
    body = build_ingest_payload(build_items(PHASE_SHAPE, plan)[0])
    assert body["source_path"] == FIRST + "/plans/job"
    assert body["source_ref"] == "fr"
    assert body["source_commit"] == plan.pinned.commit
    assert body["files"] == expected
    assert body["spec_path"] == FIRST + "/spec.md"
    assert body["spec"] == "# Real spec 1\r\n"


def test_repo_payload_includes_the_local_spec_and_refuses_links(tmp_path):
    from dataclasses import replace

    from fr import parse
    from fr_cncd.runner import CncdError, build_ingest_payload
    from fr_dispatch.item_graph import build_items

    from tests.unit.test_reachability import PHASE_SHAPE, _land_plan, _repo_with_origin

    work = _repo_with_origin(tmp_path)
    plan = parse(_land_plan(work, push=True))
    assert plan.spec_path
    spec = work / plan.spec_path
    spec.write_bytes(b"Repo text\r\n")
    item = build_items(PHASE_SHAPE, plan)[0]
    item = replace(item, payload={**item.payload, "issue_number": 1})
    body = build_ingest_payload(item)
    assert body["source_path"] == str(plan.dir.relative_to(work))
    assert body["spec_path"] == plan.spec_path
    assert body["spec"] == "Repo text\r\n"
    spec.unlink()
    spec.symlink_to(tmp_path / "outside")
    with pytest.raises(CncdError, match="symlink"):
        build_ingest_payload(item)


def test_runner_name_is_cncd():
    from fr_cncd import CncdRunner

    assert CncdRunner.name == "cncd"


def test_satisfies_runner_protocol():
    from fr_cncd import CncdRunner
    from fr_dispatch.protocols import Runner

    runner: Runner = CncdRunner(base_url="http://localhost:8787")
    assert runner.name == "cncd"


def test_declares_capabilities():
    from fr_cncd import CncdRunner

    assert CncdRunner.capabilities == frozenset({"git", "tests", "scm"})


def test_preflight_fails_cleanly_without_cncd_url():
    from fr_cncd import CncdRunner

    blocker = CncdRunner().preflight([])
    assert blocker is not None
    assert "CNCD_URL" in blocker


def test_preflight_ok_with_env(monkeypatch):
    from fr_cncd import CncdRunner

    monkeypatch.setenv("CNCD_URL", "http://cncd.local:8787")
    runner = CncdRunner()
    assert runner.preflight([]) is None
    assert runner.base_url == "http://cncd.local:8787"


def test_preflight_ignores_items_content(monkeypatch):
    """cncd's preflight is config-only — unlike VK, it never inspects the
    items it's handed (no title-to-id mapping to build)."""
    from fr_cncd import CncdRunner

    monkeypatch.setenv("CNCD_URL", "http://cncd.local:8787")
    runner = CncdRunner()
    assert runner.preflight([_item(), _item(issue_number=43)]) is None


def test_explicit_base_url_beats_env(monkeypatch):
    from fr_cncd import CncdRunner

    monkeypatch.setenv("CNCD_URL", "http://from-env:1")
    assert CncdRunner(base_url="http://explicit:2").base_url == "http://explicit:2"


def test_base_url_trailing_slash_normalized():
    from fr_cncd import CncdRunner

    assert CncdRunner(base_url="http://cncd.local:8787/").base_url == "http://cncd.local:8787"


def test_no_dedup_key_method():
    """`dedup_key` is gone — identity lives on `WorkItem.id` now."""
    from fr_cncd import CncdRunner

    assert not hasattr(CncdRunner, "dedup_key")


def test_existing_dispatches_empty_server_side_idempotence():
    """Honestly empty — even when handed items it could have answered about.

    cncd's ingest is idempotent by content hash, so a client-side snapshot
    would add nothing. The items are accepted (protocol v2 passes them so no
    adapter has to cache them from `preflight`) and deliberately ignored.
    """
    from fr_cncd import CncdRunner

    runner = CncdRunner(base_url="http://x")
    assert runner.existing_dispatches([]) == set()
    assert runner.existing_dispatches([_item()]) == set()


def test_can_dispatch_any_repo():
    from fr_cncd import CncdRunner

    runner = CncdRunner(base_url="http://x")
    assert runner.can_dispatch(_item("agentic-stoa/cnc-demo")) is True
    assert runner.can_dispatch(_item("some/other")) is True


def test_slot_budget_default_and_env_override(monkeypatch):
    from fr_cncd import CncdRunner
    from fr_cncd.runner import DEFAULT_SLOT_BUDGET

    runner = CncdRunner(base_url="http://x")
    assert runner.slot_budget() == DEFAULT_SLOT_BUDGET
    monkeypatch.setenv("CNCD_SLOT_BUDGET", "3")
    assert runner.slot_budget() == 3


def test_refresh_is_a_noop():
    from fr_cncd import CncdRunner

    CncdRunner(base_url="http://x").refresh()  # must not raise


# ── unit refusal lives in `can_dispatch` (review r5-a2) ────────────────


def _run_item(repo: str = "agentic-stoa/cnc-demo"):
    """A run-unit item — the shape `build_ingest_payload` cannot serialise."""
    from fr_dispatch.work_item import WorkItem, run_item_id

    return WorkItem(
        id=run_item_id(repo, "2026-08-31-feat-x"),
        unit="run",
        workflow="research",
        repo=repo,
        parent=None,
        inputs=(),
        payload={"run_id": "2026-08-31-feat-x"},
        tracking=None,
    )


def test_can_dispatch_refuses_a_non_phase_item():
    """`protocols.Runner.can_dispatch` is where a unit-limited runner says
    so. Accepting everything and dying in `dispatch` on
    `item.payload["plan"]` reported as `"<id>: 'plan'"` — a KeyError repr
    under `reason=backend_error`."""
    from fr_cncd import CncdRunner

    runner = CncdRunner(base_url="http://localhost:8787")

    assert runner.can_dispatch(_item()) is True
    assert runner.can_dispatch(_run_item()) is False


def test_build_ingest_payload_refuses_a_non_phase_item_by_name():
    from fr_cncd.runner import build_ingest_payload
    from fr_dispatch.item_graph import PayloadError

    with pytest.raises(PayloadError) as e:
        build_ingest_payload(_run_item())

    assert "unit 'run'" in str(e.value)
    assert "can_dispatch" in str(e.value)
