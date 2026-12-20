"""A merge is not a deliver witness (#2124). Only explicit archive retires the run."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.placement.merged import append_record, read_cache
from fr.run.model import current_run_schema_version

from tests.unit.clean_product import CleanProduct, clean_quiet, clean_stealthy, to_clean
from tests.unit.placement_product import Product, _home, quiet, tick
from tests.unit.settings_repo import git
from tests.unit.test_placement_merged_archive import _fr

__all__ = ["_home", "clean_quiet", "clean_stealthy", "quiet"]

OLD = "2026-12-01-feat-a"


def _text(
    run: str, *, review: str = "done", deliver: str = "running", branch: str = "feat/a"
) -> str:
    return yaml.safe_dump(
        {
            "schema_version": current_run_schema_version(),
            "run": run,
            "workflow": "fr-debugging@1",
            "branch": branch,
            "started": "2026-12-01T00:00:00Z",
            "cursor": "deliver",
            "steps": {
                "debug": {"state": "done"},
                "review": {"state": review},
                "deliver": {"state": deliver},
            },
        },
        sort_keys=False,
    )


def _seed(p: CleanProduct, **fields: str) -> Path:
    p.feature("a")
    cursor = p.at("a", "run")
    cursor.parent.mkdir(parents=True, exist_ok=True)
    cursor.write_text(_text(p.feature_id("a"), **fields))
    p.fr_commit("a")
    return cursor


def _owed(p: Product) -> list[str]:
    result = _fr(p.root, "status", "--format", "json")
    assert result.exit_code == 0, result.output
    return [o["clear"] for o in json.loads(result.stdout)["owed"] if o["kind"] == "orphan_run"]


def _archive(p: Product, *extra: str):
    return _fr(p.root, "archive", "--branch", "feat/a", *extra)


@pytest.mark.parametrize("archived", [False, True])
def test_converted_run_recovered_once_even_after_archive(quiet: Product, archived: bool) -> None:
    quiet.feature("a")
    cursor = quiet.feature_root("a") / KIND_DIRS["run"] / f"{OLD}.yaml"
    cursor.parent.mkdir(parents=True)
    cursor.write_text(_text(OLD))
    quiet.fr_commit("a")
    sha = quiet.merge("a")
    if archived:
        append_record(
            quiet.feature_root("a"),
            sha,
            (git(quiet.root, "rev-parse", "feat/a").strip(),),
            closeout=True,
        )
        quiet.fr_commit("a")
    to_clean(quiet)
    assert isinstance(quiet, CleanProduct)
    cursor = quiet.layout().path("run", OLD)
    before = cursor.read_bytes()
    quiet.delete_branch("a")
    assert _owed(quiet) == ["fr archive --branch feat/a"]
    pickup = _fr(quiet.root, "pickup", "--run", OLD)
    assert pickup.exit_code == 2 and "fr archive --branch feat/a" in pickup.output, pickup.output
    head = git(quiet.wt, "rev-parse", "HEAD")
    preview = _archive(quiet, "--dry-run")
    assert preview.exit_code == 0 and OLD in preview.output, preview.output
    assert git(quiet.wt, "rev-parse", "HEAD") == head
    tick()
    result = _archive(quiet)
    assert result.exit_code == 0 and "not verified" in result.output, result.output
    assert cursor.read_bytes() == before
    assert git(quiet.wt, "show", "--format=", "--name-only", "HEAD").split() == [
        str(quiet.after("a", "merged").relative_to(quiet.wt))
    ]
    assert _owed(quiet) == []
    assert any(r.closeout for r in read_cache(quiet.feature_root("a"))[0]) == archived
    head = git(quiet.wt, "rev-parse", "HEAD")
    again = _archive(quiet)
    assert again.exit_code == 0 and "not verified" in again.output, again.output
    assert git(quiet.wt, "rev-parse", "HEAD") == head
    if not archived:
        append_record(quiet.feature_root("a"), sha, (), closeout=True)
        quiet.fr_commit("a")
    for name in (OLD, quiet.layout().id_of(cursor)[1]):
        pickup = _fr(quiet.root, "pickup", "--run", name)
        assert pickup.exit_code == 0 and "not verified" in pickup.output, pickup.output
        assert OLD in pickup.output and sha[:12] in pickup.output
        assert "isolation down" not in pickup.output


@pytest.mark.parametrize("archived", [False, True])
def test_product_run_moved_to_quiet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, archived: bool
) -> None:
    """Land the product cursor, move the repository, and land the removal PR."""
    from fr.artifacts.layout import layout_for
    from fr.placement.merged import read_records

    from tests.unit import test_placement_move as move

    move.tick()
    root = move.make_repo(tmp_path)
    monkeypatch.chdir(root)
    move._no_pr(monkeypatch)
    directory = KIND_DIRS["run-archived" if archived else "run"]
    move._merge(root, "feat/a", {f"{directory}/{OLD}.yaml": _text(OLD), "a.txt": "landed\n"})
    landing = git(root, "rev-parse", "origin/main").strip()
    move._run(root, "quiet")
    move._land(root, "chore/fr-placement-move-to-quiet")
    layout = layout_for(root)
    fid = layout.feature_of_branch("feat/a")
    assert fid is not None
    cursor = layout.path("run", OLD)
    frozen = cursor.read_bytes()
    ledger = layout.after_merge(fid, "merged")
    (before,) = read_records(ledger)[0]
    assert before.merged == landing and before.moved is not archived
    assert before.closeout is archived
    status = _fr(root, "status", "--format", "json")
    assert status.exit_code == 0, status.output
    assert [o["clear"] for o in json.loads(status.stdout)["owed"]] == ["fr archive --branch feat/a"]
    assert _fr(root, "pickup", "--run", OLD).exit_code == 2
    move.tick()
    result = _fr(root, "archive", "--branch", "feat/a")
    assert result.exit_code == 0 and "not verified" in result.output, result.output
    assert cursor.read_bytes() == frozen
    assert read_records(ledger)[0][0] == before
    assert json.loads(_fr(root, "status", "--format", "json").stdout)["owed"] == []
    pickup = _fr(root, "pickup", "--run", OLD)
    assert pickup.exit_code == 0 and landing[:12] in pickup.output, pickup.output
    assert "not verified" in pickup.output


def test_stealth_pending_is_not_automatic(clean_stealthy: CleanProduct) -> None:
    p = clean_stealthy
    cursor = _seed(p, deliver="pending")
    before = cursor.read_bytes()
    assert _archive(p).exit_code == 2
    assert not p.after("a", "merged").exists()
    p.merge("a")
    tick()
    result = _archive(p)
    assert result.exit_code == 0 and "not verified" in result.output, result.output
    assert cursor.read_bytes() == before
    assert _fr(p.root, "pickup", "--run", p.feature_id("a")).exit_code == 0


@pytest.mark.parametrize(
    "fields",
    [
        {"review": "pending"},
        {"review": "failed"},
        {"deliver": "blocked"},
        {"deliver": "failed"},
        {"branch": "feat/b"},
        {"run": "another-run"},
    ],
)
def test_no_retirement_without_matching_run_and_prerequisites(
    clean_quiet: CleanProduct, fields: dict[str, str]
) -> None:
    p = clean_quiet
    cursor = _seed(p)
    cursor.write_text(_text(**{"run": p.feature_id("a"), **fields}))
    p.fr_commit("a")
    p.merge("a")
    tick()
    assert _archive(p).exit_code == 2
    assert not p.after("a", "merged").exists()
    assert _fr(p.root, "pickup", "--run", p.feature_id("a")).exit_code == 2


@pytest.mark.parametrize("push", [False, True])
def test_a_changed_cursor_is_not_the_frozen_run(clean_quiet: CleanProduct, push: bool) -> None:
    p = clean_quiet
    cursor = _seed(p, review="pending")
    p.merge("a")
    cursor.write_text(_text(p.feature_id("a")))
    p.fr_commit("a", push=push)
    assert _archive(p).exit_code == 2
    assert not p.after("a", "merged").exists()


def test_stale_note_or_local_edit_cannot_close_a_run(clean_quiet: CleanProduct) -> None:
    p = clean_quiet
    cursor = _seed(p)
    sha = p.merge("a")
    tick()
    result = _archive(p)
    assert result.exit_code == 0, result.output
    run = p.feature_id("a")
    record = p.after("a", "merged")
    original = record.read_text()
    for changed in ("pending", "done"):
        cursor.write_text(_text(run, deliver=changed))
        assert _fr(p.root, "pickup", "--run", run).exit_code == 2
    cursor.write_text(_text(run))
    data = yaml.safe_load(original)
    assert data[-1]["merged_before_deliver"]["landing"] == sha
    for field in ("landing", "feature", "run", "cursor_sha256"):
        forged = yaml.safe_load(original)
        forged[-1]["merged_before_deliver"][field] = "wrong"
        record.write_text(yaml.safe_dump(forged))
        p.fr_commit("a")
        assert _fr(p.root, "pickup", "--run", run).exit_code == 2
        assert _owed(p) == ["fr archive --branch feat/a"]


def test_open_review_cannot_be_retired(clean_quiet: CleanProduct) -> None:
    p = clean_quiet
    cursor = _seed(p)
    state = yaml.safe_load(cursor.read_text())
    state["steps"]["review"]["units"] = {
        "step/review": {"attempts": [{"dispatched": state["started"]}]}
    }
    cursor.write_text(yaml.safe_dump(state))
    p.fr_commit("a")
    p.merge("a")
    assert _owed(p) == []
    assert _archive(p).exit_code == 2
    assert _fr(p.root, "pickup", "--run", p.feature_id("a")).exit_code == 2


def test_archive_rechecks_squash_record(
    clean_quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement import merged

    from tests.unit.placement_product import FakeForge

    p = clean_quiet
    _seed(p)
    head = git(p.root, "rev-parse", "feat/a").strip()
    sha = p.merge("a", squash=True)
    tick()
    append_record(p.feature_root("a"), sha, (head,), pr=7)
    p.fr_commit("a")
    assert _archive(p).exit_code == 2
    for tip in (sha, head):
        forge = FakeForge({"feat/a": [merged.MergedPr(7, tip, sha)]})
        monkeypatch.setattr(merged, "forge_for", lambda root, forge=forge: (forge, ""))
        result = _archive(p)
        assert result.exit_code == (0 if tip == head else 2), result.output
    assert _fr(p.root, "pickup", "--run", p.feature_id("a")).exit_code == 0


def test_flow_ledger_dirty_note_and_stale_cache(clean_quiet: CleanProduct) -> None:
    p = clean_quiet
    _seed(p)
    landing = p.merge("a")
    tick()
    record = p.after("a", "merged")
    record.parent.mkdir(parents=True, exist_ok=True)
    previous = {"merged": landing, "closeout": True, "extra": "keep me"}
    record.write_text(json.dumps([previous]))
    p.fr_commit("a")
    assert _archive(p).exit_code == 0
    data = yaml.safe_load(record.read_text())
    assert data[0] == previous
    note = data[-1]
    record.write_text(json.dumps(data))
    assert _archive(p).exit_code == 2
    record.write_text(
        yaml.safe_dump(data + [{"merged": git(p.root, "rev-parse", landing + "^").strip()}])
    )
    p.fr_commit("a")
    assert _archive(p).exit_code == 0
    assert yaml.safe_load(record.read_text()).count(note) == 1
    assert _owed(p) == []
