"""Closing an op that names rows walks them, in the commit of the op's own record (spec
2026-12-batch-premerge-ops-coverage R10, R11, R13): `fr ops prove`, `attest` and `apply`."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app

from tests.unit.acceptance_helpers import FRAGMENTS_REL
from tests.unit.clean_product import CleanProduct, clean_quiet, clean_stealthy
from tests.unit.ops_row_support import (
    FRAGMENT,
    OPS,
    PLAN_REL,
    cli,
    commit,
    journal,
    ops,
    planned,
    prompt,
    rows,
    write_ops,
)
from tests.unit.placement_product import _home
from tests.unit.settings_repo import git

__all__ = ["_home", "clean_quiet", "clean_stealthy", "planned", "prompt"]


def _last_commit_files(root: Path) -> set[str]:
    return set(git(root, "show", "--name-only", "--format=", "HEAD").split())


def _walks(root: Path, rid: str = "live") -> list[dict]:
    return list(rows(root)[rid].get("walks") or [])


def _op(oid: str, extra: str) -> str:
    return f"  - id: {oid}\n    summary: {oid}\n    phase: pre-merge\n{extra}"


def test_a_proof_writes_its_record_and_the_walk_in_one_commit(planned: Path) -> None:
    res = ops("prove", "walk-live", "--note", "walked it live")
    assert res.exit_code == 0, res.output
    assert "row live: walked" in res.output
    (walk,) = _walks(planned)
    assert (walk["harness"], walk["model"], walk["strategy"], walk["outcome"]) == (
        "operator", "human", "prerelease", "pass",
    )  # fmt: skip
    assert walk["evidence"] == "ops: walk-live (op-walk-live-1)"
    assert rows(planned)["live"]["status"] == "walked"
    changed = _last_commit_files(planned)
    assert FRAGMENT in changed and any(p.endswith("journal.md") or "journals" in p
                                       for p in changed)  # fmt: skip
    assert git(planned, "status", "--porcelain").strip() == ""


def test_an_attestation_walks_the_row(planned: Path) -> None:
    write_ops(planned, OPS.replace("    check: proof\n    rows: [live]", "    rows: [live]"))
    res = ops("attest", "walk-live", "--note", "did it by hand")
    assert res.exit_code == 0, res.output
    (walk,) = _walks(planned)
    assert (walk["harness"], walk["model"]) == ("operator", "human")
    assert rows(planned)["live"]["status"] == "walked"


def test_a_passing_check_walks_the_row_as_the_probe(planned: Path) -> None:
    write_ops(planned, "schema_version: 4\nops:\n" + _op("walk-live", "    check: 'true'\n"
                                                         "    rows: [live]\n"))  # fmt: skip
    res = ops("apply", "walk-live", "--yes")
    assert res.exit_code == 0, res.output
    (walk,) = _walks(planned)
    assert (walk["harness"], walk["model"]) == ("fr-ops-probe", "op:walk-live")
    assert FRAGMENT in _last_commit_files(planned)


def test_two_ops_on_one_row_walk_it_once_both_are_closed(planned: Path) -> None:
    both = "schema_version: 4\nops:\n" + "".join(
        _op(o, "    check: proof\n    rows: [live]\n") for o in ("first", "second")
    )
    write_ops(planned, both)
    assert ops("prove", "first", "--note", "one").exit_code == 0
    assert _walks(planned) == [] and rows(planned)["live"]["status"] == "walk-owed"
    assert ops("prove", "second", "--note", "two").exit_code == 0
    (walk,) = _walks(planned)
    assert walk["evidence"] == "ops: first (op-first-1), second (op-second-1)"


def test_harness_and_model_reach_the_walk_and_a_second_harness_stays_owed(planned: Path) -> None:
    data = yaml.safe_load((planned / FRAGMENT).read_text())
    data["rows"][0]["harnesses"] = ["claude-code", "opencode"]
    (planned / FRAGMENT).write_text(yaml.safe_dump(data, sort_keys=False))
    commit(planned, "harnesses")
    write_ops(planned, OPS)
    res = ops("prove", "walk-live", "--note", "walked", "--harness", "claude-code",
              "--model", "opus")  # fmt: skip
    assert res.exit_code == 0, res.output
    assert "still owed: opencode" in res.output
    (walk,) = _walks(planned)
    assert (walk["harness"], walk["model"]) == ("claude-code", "opus")
    assert rows(planned)["live"]["status"] == "walk-owed"
    assert "harness: claude-code" in journal(planned) and "model: opus" in journal(planned)


def test_a_row_merged_by_an_earlier_feature_is_amended_into_the_branchs_fragment(
    planned: Path,
) -> None:
    git(planned, "push", "-q", "origin", "HEAD:main")
    git(planned, "fetch", "-q", "origin")
    res = ops("prove", "walk-live", "--note", "walked")
    assert res.exit_code == 0, res.output
    data = yaml.safe_load((planned / FRAGMENT).read_text())
    (amendment,) = data["amendments"]
    assert amendment["row"] == "live" and amendment["status"] == "walked"
    assert amendment["walk"]["evidence"] == "ops: walk-live (op-walk-live-1)"
    assert data["rows"][0].get("walks") in (None, [])


def _marker_ops(planned: Path, marker: Path) -> None:
    check = f"    check: test -f {marker}\n    apply: touch {marker}\n    rows: [live]\n"
    write_ops(planned, "schema_version: 4\nops:\n" + _op("walk-live", check))


def test_a_later_open_record_writes_a_failing_walk_and_walk_owed(
    planned: Path, tmp_path: Path
) -> None:
    marker = tmp_path / "applied"
    _marker_ops(planned, marker)
    assert ops("apply", "walk-live", "--yes").exit_code == 0
    assert rows(planned)["live"]["status"] == "walked"
    write_ops(planned, "schema_version: 4\nops:\n" + _op(
        "walk-live", f"    check: test -f {marker}.gone\n    apply: touch {marker}\n"
                     "    rows: [live]\n"
    ))  # fmt: skip
    res = ops("apply", "walk-live", "--yes")
    assert res.exit_code == 1, res.output
    walks = _walks(planned)
    assert [w["outcome"] for w in walks] == ["pass", "fail"]
    assert "recorded open" in walks[-1]["evidence"]
    assert rows(planned)["live"]["status"] == "walk-owed"
    assert FRAGMENT in _last_commit_files(planned)


def test_an_open_record_on_a_row_no_op_walked_writes_nothing(planned: Path, tmp_path: Path) -> None:
    write_ops(planned, "schema_version: 4\nops:\n" + _op(
        "walk-live", f"    check: 'false'\n    apply: touch {tmp_path / 'x'}\n    rows: [live]\n"
    ))  # fmt: skip
    before = (planned / FRAGMENT).read_text()
    assert ops("apply", "walk-live", "--yes").exit_code == 1
    assert (planned / FRAGMENT).read_text() == before
    assert "result: open" in journal(planned)


# --- the failure paths (R10's order of writes) ----------------------------------------------


def _unchanged(planned: Path, res, says: str) -> None:  # type: ignore[no-untyped-def]
    assert res.exit_code == 2 and says in res.output, res.output
    assert "op walk-live" not in journal(planned)


def test_an_unknown_row_refuses_before_the_op_runs(planned: Path) -> None:
    write_ops(planned, OPS.replace("rows: [live]", "rows: [nope]"))
    _unchanged(planned, ops("prove", "walk-live", "--note", "x"), "nope")


def test_a_row_whose_strategy_does_not_resolve_refuses_before_the_op_runs(planned: Path) -> None:
    """l-tests-r8: a walk of an unknown strategy would sign off a row nobody can judge."""
    data = yaml.safe_load((planned / FRAGMENT).read_text())
    data["rows"][0]["verify"] = "client-lvie"
    (planned / FRAGMENT).write_text(yaml.safe_dump(data, sort_keys=False))
    write_ops(planned, OPS)
    res = ops("prove", "walk-live", "--note", "x")
    _unchanged(planned, res, "the strategy of row(s) live does not resolve")
    assert _walks(planned) == []


@pytest.mark.parametrize("flag", ["--harness", "--model"])
@pytest.mark.parametrize("value", ["", " ", "two\nlines", "two\rlines"])
def test_a_walker_that_is_no_one_line_refuses(planned: Path, flag: str, value: str) -> None:
    """R11, l-tests-r8: it goes into the walk and into the record's `key: value` body."""
    res = ops("prove", "walk-live", "--note", "x", flag, value)
    _unchanged(planned, res, f"{flag} must be one non-empty line")
    assert _walks(planned) == []


def test_an_unreadable_fragment_refuses_before_the_op_runs(planned: Path) -> None:
    (planned / FRAGMENT).write_text("rows: [: broken\n")
    commit(planned, "broken")
    write_ops(planned, OPS)
    _unchanged(planned, ops("prove", "walk-live", "--note", "x"), "cannot")


def test_a_dirty_fragment_refuses_before_the_op_runs(planned: Path, prompt) -> None:  # type: ignore[no-untyped-def]
    (planned / FRAGMENTS_REL / "2026-12-01-walk.yaml").write_text(
        (planned / FRAGMENT).read_text() + "# an edit nobody committed\n"
    )
    res = ops("prove", "walk-live", "--note", "x")
    # trust refuses any uncommitted path first; either way nothing is recorded or walked
    assert res.exit_code == 2 and "uncommitted" in res.output, res.output
    assert "op walk-live" not in journal(planned) and prompt.asked == []


def test_a_fragment_the_walk_finds_dirty_refuses(planned: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr("fr.ops.record_commit._dirty", lambda path: path.suffix == ".yaml")
    _unchanged(planned, ops("prove", "walk-live", "--note", "x"), "uncommitted changes")


def test_a_failed_commit_leaves_both_files_and_says_so(
    planned: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*a: object, **k: object) -> object:
        raise OSError("disk full")

    monkeypatch.setattr("fr.ops.placement_writes.commit_records", refuse)
    head = git(planned, "rev-parse", "HEAD")
    res = ops("prove", "walk-live", "--note", "walked")
    assert res.exit_code == 0, res.output
    assert "not committed" in res.output and "disk full" in res.output
    assert "result: proof" in journal(planned) and _walks(planned)
    assert git(planned, "rev-parse", "HEAD") == head


def test_an_op_its_check_closed_before_it_named_the_row_gets_the_walk_from_apply(
    planned: Path, tmp_path: Path
) -> None:
    marker = tmp_path / "applied"
    marker.write_text("")
    count = tmp_path / "runs"
    check = f"    check: test -f {marker}\n    apply: echo run >> {count}\n"
    write_ops(planned, "schema_version: 4\nops:\n" + _op("walk-live", check))
    assert ops("apply", "walk-live", "--yes").exit_code == 0  # found done, recorded
    assert _walks(planned) == []
    write_ops(planned, "schema_version: 4\nops:\n" + _op("walk-live", check + "    rows: [live]\n"))
    res = ops("apply", "walk-live", "--yes")
    assert res.exit_code == 0, res.output
    assert "its rows walked" in res.output
    (walk,) = _walks(planned)
    assert walk["harness"] == "fr-ops-probe"
    assert not count.exists()  # its apply was never run
    assert FRAGMENT in _last_commit_files(planned)
    again = ops("apply", "walk-live", "--yes")
    assert again.exit_code == 0 and len(_walks(planned)) == 1


def test_a_proof_from_before_the_op_named_the_row_is_recorded_again(planned: Path) -> None:
    write_ops(planned, OPS.replace("    rows: [live]\n", ""))
    assert ops("prove", "walk-live", "--note", "before").exit_code == 0
    write_ops(planned, OPS)
    assert "OPEN" in ops("status", "walk-live").output
    assert ops("prove", "walk-live", "--note", "again").exit_code == 0
    assert len(_walks(planned)) == 1


def test_the_journal_and_the_fragment_stay_committed_together(planned: Path) -> None:
    assert ops("prove", "walk-live", "--note", "walked").exit_code == 0
    shown = subprocess.run(["git", "-C", str(planned), "log", "-1", "--format=%s"],
                           capture_output=True, text=True, check=True).stdout  # fmt: skip
    assert "op-walk-live-1" in shown


# --- under quiet and stealth: the record and the walk are one commit on the placement branch --


@pytest.fixture(params=["clean_quiet", "clean_stealthy"])
def placed(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prompt
) -> tuple[CleanProduct, str]:  # type: ignore[no-untyped-def]
    """Feature `a` holding run r1, its spec, its `prerelease` row `live` and its plan `p` with
    `OPS`, pushed and trusted, inside an ops profile: the product and the `--plan` to name."""
    from fr.artifacts.layout import repo_rel
    from fr.run.model import RunState, StepRecord, dump_run_state

    product: CleanProduct = request.getfixturevalue(request.param)
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    from fr.ops.load import OpsConfig

    monkeypatch.setattr("fr.ops.profile.in_ops_profile", lambda *a, **k: True)
    # the trust grant and the protected configuration space have their own tests; here the
    # op set counts as trusted and `.fr/ops.yaml` as empty
    monkeypatch.setattr("fr.ops.load.load_ops_config", lambda root: OpsConfig())
    monkeypatch.setattr("fr.commands.ops_cmd._current_fingerprint", lambda *a: ({}, {}))
    monkeypatch.setattr("fr.commands.ops_cmd._require_trust", lambda *a: None)
    product.feature("a")
    git(product.root, "checkout", "-q", "feat/a")
    fid = product.feature_id("a")
    row = {"id": "live", "capability": "c", "acceptance": "it holds", "status": "walk-owed",
           "verify": "prerelease"}  # fmt: skip
    product.write_fragment("a", [row])
    state = RunState(
        run=fid, workflow="fr-goal@2", branch="feat/a", started="2026-12-01T00:00:00+00:00",
        cursor="deliver",
        steps={
            "design": StepRecord(state="done", emitted={"spec": repo_rel("spec", fid)}),
            "plan": StepRecord(state="done", emitted={"plan": repo_rel("plan", f"{fid}--p")}),
        },
    )  # fmt: skip
    run_path = product.layout().path("run", fid, feature=fid)
    run_rel = run_path.relative_to(product.feature_root("a"))
    product.write(
        "a",
        {
            "spec.md": "# a\n\n## Requirements\n\nR1. It holds.\n",
            "plans/p/_meta.yaml": "slug: p\n",
            "plans/p/ops.yaml": OPS,
            str(run_rel): dump_run_state(state),
        },
    )
    return product, str(product.at("a", "plan", "p"))


def test_quiet_and_stealth_commit_the_record_and_the_walk_together(
    placed: tuple[CleanProduct, str],
) -> None:
    product, plan = placed
    res = cli.invoke(app, ["ops", "prove", "walk-live", "--note", "walked", "--plan", plan])
    assert res.exit_code == 0, res.output
    fragment = product.feature_root("a") / "acceptance.yaml"
    (walk,) = yaml.safe_load(fragment.read_text())["rows"][0]["walks"]
    assert walk["evidence"] == "ops: walk-live (op-walk-live-1)"
    top = Path(git(fragment.parent, "rev-parse", "--show-toplevel").strip())
    changed = git(top, "show", "--name-only", "--format=", "HEAD").split()
    assert str(fragment.relative_to(top)) in changed
    assert any(p.endswith("journal.md") for p in changed), changed
    assert git(top, "status", "--porcelain").strip() == ""


def test_under_stealth_a_refused_push_takes_back_the_record_and_the_walk(
    placed: tuple[CleanProduct, str],
) -> None:
    product, plan = placed
    if product.space.placement != "stealth":
        pytest.skip("only stealth pushes the record itself")
    fragment = product.feature_root("a") / "acceptance.yaml"
    top = Path(git(fragment.parent, "rev-parse", "--show-toplevel").strip())
    before = fragment.read_text()
    git(top, "remote", "set-url", "origin", str(top.parent / "gone.git"))
    res = cli.invoke(app, ["ops", "prove", "walk-live", "--note", "walked", "--plan", plan])
    assert res.exit_code == 2, res.output
    assert fragment.read_text() == before
    journals = "".join(p.read_text() for p in product.feature_root("a").rglob("journal.md"))
    assert "op walk-live" not in journals


# --- a debug run's row: its pinned declaration's op walks it too ----------------------------


def test_a_debug_runs_op_walks_the_row_its_feature_adds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import ops_cmd
    from fr.ops.coverage import OwedRow

    from tests.unit.test_ops_run_source import Prompt, _commit
    from tests.unit.test_solo_debug import _delivering

    declaration = {
        "schema_version": 2,
        "ops": [{"id": "enable", "phase": "pre-merge", "summary": "Enable the flag",
                 "check": "proof", "rows": ["live"]}],
    }  # fmt: skip
    monkeypatch.setattr(
        "fr.ops.coverage.feature_rows", lambda root: [OwedRow("live", "prerelease")]
    )
    root, cli_ = _delivering(tmp_path, monkeypatch, declaration)
    fragment = root / FRAGMENTS_REL / "bug.yaml"
    fragment.parent.mkdir(parents=True, exist_ok=True)
    fragment.write_text(yaml.safe_dump({
        "schema_version": 2, "feature": "bug", "repo": "o/r",
        "rows": [{"id": "live", "capability": "c", "acceptance": "it holds",
                  "origin": ["spec:bug#R1"], "status": "walk-owed", "verify": "prerelease"}],
    }, sort_keys=False))  # fmt: skip
    _commit(root)
    if "b" not in git(root, "branch", "--list", "b"):
        git(root, "branch", "b")
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    monkeypatch.setattr("fr.ops.profile.in_ops_profile", lambda *a, **k: True)
    monkeypatch.setattr(ops_cmd, "_prompt", Prompt)
    monkeypatch.setattr(ops_cmd, "_interactive", lambda: True)
    monkeypatch.setattr("typer.confirm", lambda *a, **k: True)
    assert cli_("ops", "trust", "--run", "r").exit_code == 0
    _commit(root)
    res = cli_("ops", "prove", "enable", "--run", "r", "--note", "flag is on")
    assert res.exit_code == 0, res.output
    (row,) = yaml.safe_load(fragment.read_text())["rows"]
    (walk,) = row["walks"]
    assert walk["evidence"] == "ops: enable (op-enable-1)" and row["status"] == "walked"
    assert str(fragment.relative_to(root)) in _last_commit_files(root)


# --- review p2-r4, p2-r7, p2-r8, p2-r9, p2-r10, p2-r11 -------------------------------------


def test_an_owed_walk_never_commits_a_journal_already_dirty(planned: Path, tmp_path: Path) -> None:
    """p2-r4: the walk an earlier closure owes is written, but a hand edit already in the
    journal is never committed with it."""
    marker = tmp_path / "applied"
    marker.write_text("")
    check = f"    check: test -f {marker}\n    apply: 'true'\n"
    write_ops(planned, "schema_version: 4\nops:\n" + _op("walk-live", check))
    assert ops("apply", "walk-live", "--yes").exit_code == 0
    write_ops(planned, "schema_version: 4\nops:\n" + _op("walk-live", check + "    rows: [live]\n"))
    (path,) = (planned / ARTIFACT_ROOT / "journals/plans").glob("*.md")
    path.write_text(path.read_text() + "\nA hand edit nobody committed.\n")
    res = ops("apply", "walk-live", "--yes")
    assert res.exit_code == 0, res.output
    assert "not committed" in res.output and _walks(planned)
    assert "A hand edit" not in git(planned, "show", "HEAD:" + str(path.relative_to(planned)))


def test_again_records_a_closed_check_as_a_new_entry_with_a_new_walk(planned: Path) -> None:
    """p2-r7: `--again` is how the stage gets a walk its pin or PR head does not carry; a plain
    rerun with nothing owed writes nothing."""
    write_ops(planned, "schema_version: 4\nops:\n" + _op("walk-live", "    check: 'true'\n"
                                                         "    rows: [live]\n"))  # fmt: skip
    assert ops("apply", "walk-live", "--yes").exit_code == 0
    before = journal(planned)
    assert ops("apply", "walk-live", "--yes").exit_code == 0
    assert journal(planned) == before and len(_walks(planned)) == 1
    res = ops("apply", "walk-live", "--yes", "--again")
    assert res.exit_code == 0, res.output
    assert [w["evidence"] for w in _walks(planned)] == [
        "ops: walk-live (op-walk-live-1)", "ops: walk-live (op-walk-live-2)"
    ]  # fmt: skip


def test_a_row_is_walked_once_every_op_is_closed_and_one_is_done(planned: Path) -> None:
    """p2-r8: an op closed N/A is closed; with another DONE the row is walked."""
    write_ops(planned, "schema_version: 4\nops:\n"
              + _op("skip", "    check: 'false'\n    na_if: 'true'\n    rows: [live]\n")
              + _op("walk-live", "    check: proof\n    rows: [live]\n"))  # fmt: skip
    assert ops("apply", "skip", "--yes").exit_code == 0  # recorded N/A
    assert _walks(planned) == []
    assert ops("prove", "walk-live", "--note", "walked").exit_code == 0
    (walk,) = _walks(planned)
    assert walk["evidence"] == "ops: walk-live (op-walk-live-1)"


def test_the_walker_is_the_closer_of_an_owed_harness(planned: Path) -> None:
    """p2-r11: the last closer does not pick the harness; the one still owed does."""
    data = yaml.safe_load((planned / FRAGMENT).read_text())
    data["rows"][0]["harnesses"] = ["claude-code", "opencode"]
    (planned / FRAGMENT).write_text(yaml.safe_dump(data, sort_keys=False))
    commit(planned, "harnesses")
    write_ops(planned, "schema_version: 4\nops:\n" + "".join(
        _op(o, "    check: proof\n    rows: [live]\n") for o in ("a", "b")))  # fmt: skip
    assert (
        ops("prove", "a", "--note", "x", "--harness", "claude-code", "--model", "m").exit_code == 0
    )
    assert ops("prove", "b", "--note", "y").exit_code == 0
    (walk,) = _walks(planned)
    assert walk["harness"] == "claude-code"
    # the command the stage prints for the harness still owed, run as printed
    res = ops("prove", "b", "--run", "r1", "--note", "z", "--harness", "opencode", "--model", "m")
    assert res.exit_code == 0, res.output
    assert [w["harness"] for w in _walks(planned)] == ["claude-code", "opencode"]
    assert rows(planned)["live"]["status"] == "walked"


def test_two_runs_of_one_plan_name_the_run_to_pass(planned: Path) -> None:
    """p2-r10: the refusal names `--run <id>`, which then works; an unreadable run is said."""
    from fr.run.model import load_run_state, save_run_state

    second = load_run_state(planned, "r1").model_copy(update={"run": "r2"})
    save_run_state(planned, second)
    commit(planned, "r2")
    res = ops("prove", "walk-live", "--note", "x")
    assert res.exit_code == 2 and "`--run r1`" in res.output and "`--run r2`" in res.output
    assert ops("prove", "walk-live", "--run", "r1", "--note", "x").exit_code == 0
    (planned / ARTIFACT_ROOT / "runs/r2.yaml").write_text("schema_version: [\n")
    commit(planned, "broken")
    res = ops("prove", "walk-live", "--note", "again")
    assert res.exit_code == 2 and "cannot be read: r2" in res.output, res.output


def test_a_debug_run_amends_a_merged_row_in_its_branchs_one_fragment(tmp_path: Path) -> None:
    """p2-r9: under `repo` the walk of a merged row goes to the one fragment of the branch that
    amends it; several refuse."""
    from fr.ops.row_walks import RowWalkError, _amending_fragment
    from fr.record.apply import acceptance_writes
    from fr.record.model import AcceptanceItem

    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    folder = root / FRAGMENTS_REL
    folder.mkdir(parents=True)
    row = {"id": "live", "capability": "c", "acceptance": "it holds", "status": "walk-owed",
           "origin": ["spec:earlier#R1"], "verify": "prerelease"}  # fmt: skip
    (folder / "earlier.yaml").write_text(yaml.safe_dump(
        {"schema_version": 2, "feature": "earlier", "repo": "o/r", "rows": [row]}))  # fmt: skip
    commit(root, "earlier")
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "-b", "fix")
    amend = {"row": "live", "op": "set-status", "base": 0, "why": "w", "status": "walk-owed",
             "notes": "n"}  # fmt: skip
    (folder / "bug.yaml").write_text(yaml.safe_dump(
        {"schema_version": 2, "feature": "bug", "repo": "o/r", "amendments": [amend]}))  # fmt: skip
    commit(root, "bug")
    assert _amending_fragment(root, "live") == "bug"
    walk = {"strategy": "prerelease", "harness": "operator", "model": "human", "outcome": "pass",
            "at": "2026-12-30T10:00:00Z", "evidence": "ops: e (op-e-1)"}  # fmt: skip
    item = AcceptanceItem.model_validate({"id": "live", "status": "walked", "notes": "w",
                                          "walk": walk})  # fmt: skip
    writes, _ = acceptance_writes(root, [item], feature="bug")
    assert (
        list(writes) == [folder / "bug.yaml"] and "ops: e (op-e-1)" in writes[folder / "bug.yaml"]
    )
    (folder / "other.yaml").write_text(yaml.safe_dump(
        {"schema_version": 2, "feature": "other", "repo": "o/r",
         "amendments": [amend]}))  # fmt: skip
    with pytest.raises(RowWalkError, match="several fragments"):
        _amending_fragment(root, "live")


def _amended(feature: str, notes: list[str]) -> dict[str, str]:
    data = {"schema_version": 2, "feature": feature, "repo": "o/r", "amendments": [
        {"row": "live", "op": "set-status", "base": n, "why": "w", "status": "walk-owed",
         "notes": note} for n, note in enumerate(notes)]}  # fmt: skip
    return {f"{FRAGMENTS_REL}/{feature}.yaml": yaml.safe_dump(data, sort_keys=False)}


def test_only_amendments_added_since_the_merge_base_are_the_branchs_own(tmp_path: Path) -> None:
    """p2-r17: a fragment only main changed since the fork, and one of an earlier feature that
    the branch changed without amending the row again, are not where its walk goes."""
    from fr.ops.row_walks import RowWalkError, _amending_fragment

    from tests.unit.settings_repo import make_repo

    def write(files: dict[str, str]) -> None:
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        commit(root)

    root = make_repo(tmp_path)
    write(_amended("second", ["one"]))
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "-b", "fix")
    write({k: v + "# a comment\n" for k, v in _amended("second", ["one"]).items()})
    assert _amending_fragment(root, "live") is None
    write(_amended("bug", ["mine"]))
    git(root, "checkout", "-q", "main")
    write(_amended("second", ["one", "two"]))
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "fix")
    assert _amending_fragment(root, "live") == "bug"
    write(_amended("second", ["one", "ours"]))
    with pytest.raises(RowWalkError, match="several fragments"):
        _amending_fragment(root, "live")


def test_no_merge_base_refuses_and_its_fetch_clears_it(tmp_path: Path) -> None:
    import re
    import shlex

    from fr.ops.row_walks import RowWalkError, _amending_fragment

    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    git(root, "checkout", "-q", "-b", "fix")
    for rel, text in _amended("bug", ["mine"]).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    commit(root)
    git(root, "push", "-q", "origin", "fix")
    git(root, "checkout", "-q", "main")
    commit(root, "main moves")
    git(root, "push", "-q", "origin", "main")
    shallow = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--no-single-branch", "-b", "fix",
                    f"file://{tmp_path / 'origin.git'}", str(shallow)], check=True)  # fmt: skip
    with pytest.raises(RowWalkError) as caught:
        _amending_fragment(shallow, "live")
    (command,) = re.findall(r"`(git fetch [^`]+)`", str(caught.value))
    subprocess.run(shlex.split(command), cwd=shallow, check=True, capture_output=True)
    assert _amending_fragment(shallow, "live") == "bug"


def test_a_shallow_clone_and_a_missing_branch_name_the_fetch_that_clears_them(
    tmp_path: Path,
) -> None:
    """p2-r10 with real git: each message's fetch, run as printed, lets the head be told."""
    import re
    import shlex

    from fr.ops.binding import BindingError, pr_head

    from tests.unit.settings_repo import make_repo

    work = make_repo(tmp_path)
    git(work, "checkout", "-q", "-b", "feat/x")
    for n in range(3):
        (work / "f.txt").write_text(f"{n}\n")
        git(work, "add", "-A")
        git(work, "commit", "-qm", f"pr {n}")
    git(work, "push", "-q", "origin", "feat/x")
    base = git(work, "rev-parse", "HEAD").strip()
    shallow = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--no-single-branch",
                    f"file://{tmp_path / 'origin.git'}", str(shallow)], check=True)  # fmt: skip
    git(shallow, "checkout", "-q", "-b", "chore/ops", "origin/main")

    def run_printed(where: Path, exc: BindingError) -> None:
        (command,) = re.findall(r"`(git fetch [^`]+)`", str(exc))
        subprocess.run(["git", "-C", str(where), *shlex.split(command)[1:]], check=True,
                       capture_output=True)  # fmt: skip

    with pytest.raises(BindingError, match="unshallow") as caught:
        pr_head(shallow, "feat/x")
    run_printed(shallow, caught.value)
    assert pr_head(shallow, "feat/x") == git(shallow, "merge-base", "HEAD", "origin/feat/x").strip()
    git(shallow, "update-ref", "-d", "refs/remotes/origin/feat/x")
    git(shallow, "branch", "-q", "-D", "feat/x") if "feat/x" in git(shallow, "branch") else None
    with pytest.raises(BindingError, match="is not here") as caught:
        pr_head(shallow, "feat/x")
    run_printed(shallow, caught.value)
    assert pr_head(shallow, "feat/x") and base


def test_an_unreadable_default_ref_refuses_and_its_fetch_clears_it(tmp_path: Path) -> None:
    """p2-r9: with a remote, an unknown default branch is never "nothing merged"."""
    from fr.ops.row_walks import RowWalkError, _amending_fragment

    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    (root / FRAGMENTS_REL).mkdir(parents=True)
    git(root, "remote", "set-head", "origin", "-d")
    git(root, "update-ref", "-d", "refs/remotes/origin/main")
    with pytest.raises(RowWalkError, match="git fetch origin") as caught:
        _amending_fragment(root, "live")
    assert "git remote set-head origin -a" in str(caught.value)
    git(root, "fetch", "-q", "origin")
    git(root, "remote", "set-head", "origin", "-a")
    assert _amending_fragment(root, "live") is None
    lone = tmp_path / "lone"
    git(tmp_path, "init", "-q", str(lone))
    (lone / FRAGMENTS_REL).mkdir(parents=True)
    assert _amending_fragment(lone, "live") is None  # no remote at all


# --- a walk that cannot be written, an ambiguous remote, and what a person is asked ----------


def _read_only_after_the_check(planned: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The fragment's directory turns read-only once the rows were checked; the directory."""
    from fr.ops.row_walks import OpRows

    folder, check = (planned / FRAGMENT).parent, OpRows.check

    def then_close(self: OpRows) -> None:
        check(self)
        folder.chmod(0o555)

    monkeypatch.setattr(OpRows, "check", then_close)
    return folder


def test_a_walk_that_cannot_be_written_leaves_the_record_said_and_committed(
    planned: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r2: the op's result stands, no walk is announced, and the command the message
    names writes it."""
    with monkeypatch.context() as patch:
        folder = _read_only_after_the_check(planned, patch)
        res = ops("prove", "walk-live", "--note", "walked it")
        folder.chmod(0o755)
    assert res.exit_code == 0, (res.output, res.exception)
    assert "op-walk-live-1 is recorded, but its rows were not walked" in res.output
    assert "Permission denied" in res.output and "`fr ops apply walk-live --yes`" in res.output
    assert "row live" not in res.output and _walks(planned) == []
    assert git(planned, "status", "--porcelain").strip() == ""
    assert any("journals" in p for p in _last_commit_files(planned))
    done = ops("apply", "walk-live", "--yes")
    assert done.exit_code == 0 and "row live: walked" in done.output, done.output
    assert [w["evidence"] for w in _walks(planned)] == ["ops: walk-live (op-walk-live-1)"]


def test_an_owed_walk_that_cannot_be_written_is_said_by_apply(
    planned: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r2: the walk of an op that closed earlier (R13)."""
    check = "    check: 'true'\n"
    write_ops(planned, "schema_version: 4\nops:\n" + _op("walk-live", check))
    assert ops("apply", "walk-live", "--yes").exit_code == 0
    write_ops(planned, "schema_version: 4\nops:\n" + _op("walk-live", check + "    rows: [live]\n"))
    folder = _read_only_after_the_check(planned, monkeypatch)
    res = ops("apply", "walk-live", "--yes")
    folder.chmod(0o755)
    assert res.exit_code == 0, (res.output, res.exception)
    assert "walk-live is closed already, but its rows were not walked" in res.output
    assert "row live" not in res.output and "its rows walked" not in res.output


def test_of_several_fragments_all_are_written_or_none(tmp_path: Path) -> None:
    from fr.ops.row_walks import _write_all

    first, new = tmp_path / "a.yaml", tmp_path / "b.yaml"
    first.write_text("was\n")
    (tmp_path / "file").write_text("")
    with pytest.raises(OSError):
        _write_all({first: "now\n", new: "now\n", tmp_path / "file" / "c.yaml": "now\n"})
    assert first.read_text() == "was\n" and not new.exists()


def test_an_ambiguous_remote_is_refused_with_its_own_remedy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r4: no `origin` to fetch from; and a listing that failed is not "no remote"."""
    from fr.ops.row_walks import RowWalkError, _amending_fragment

    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    (root / FRAGMENTS_REL).mkdir(parents=True)
    git(root, "remote", "rename", "origin", "up")
    git(root, "remote", "add", "fork", str(tmp_path / "origin.git"))
    with pytest.raises(RowWalkError, match="checkout.defaultRemote <name>") as caught:
        _amending_fragment(root, "live")
    assert "origin" not in str(caught.value).replace(str(tmp_path), "")
    git(root, "config", "checkout.defaultRemote", "up")
    git(root, "fetch", "-q", "up")
    git(root, "remote", "set-head", "up", "-a")
    assert _amending_fragment(root, "live") is None
    not_a_repo = tmp_path / "gone"
    not_a_repo.mkdir()
    monkeypatch.setattr("fr.artifacts.paths.outside_repo", lambda root: None)
    with pytest.raises(RowWalkError, match="could not list remotes"):
        _amending_fragment(not_a_repo, "live")


def test_what_a_person_confirms_names_the_rows_and_who_walks_them(planned: Path, prompt) -> None:  # type: ignore[no-untyped-def]
    """l-security-r2: an op's summary alone does not say that a row is signed off with it."""
    from fr.ops.load import OpsConfig, load_ops
    from fr.ops.trust import describe

    assert (
        ops("prove", "walk-live", "--note", "x", "--harness", "h1", "--model", "m1").exit_code == 0
    )
    assert "walks the acceptance rows: live (as h1 / m1)" in prompt.asked[-1]
    assert ops("prove", "plain", "--note", "x").exit_code == 0
    assert "acceptance rows" not in prompt.asked[-1]
    write_ops(planned, OPS.replace("    check: proof\n    rows: [live]", "    rows: [live]"))
    assert ops("attest", "walk-live", "--note", "x").exit_code == 0
    assert "walks the acceptance rows: live (as operator / human)" in prompt.asked[-1]
    shown = describe(load_ops(planned / PLAN_REL, planned).ops, OpsConfig(), planned)
    assert shown.count("rows (closing it walks them): live") == 1


def test_no_control_character_of_the_pr_reaches_the_terminal(planned: Path) -> None:
    """l-security-r4: `fr ops` output and the question at the terminal quote the PR's text."""
    import os

    from fr.ops.apply import TtyPrompt

    hand = '    check: proof\n    commands: ["open it\\e[2J\\e[Hforged"]\n'
    write_ops(planned, OPS.replace("    check: proof\n", hand, 1))
    shown = ops("apply", "walk-live", "--yes")
    assert "open it[2J[Hforged" in shown.output and "\x1b" not in shown.output, shown.output

    screen, terminal = os.openpty()
    try:
        os.write(screen, b"y\n")
        assert TtyPrompt(os.ttyname(terminal)).confirm("prove x\x1b[2J — a\x9bforged summary")
        said = os.read(screen, 4096).decode()
    finally:
        os.close(screen)
        os.close(terminal)
    assert "prove x[2J — aforged summary" in said and "\x1b" not in said
