"""`fr verification walk` — the candidate install, the smoke, each row's scenario
and the log (spec 2026-10-06-verification-strategies §C, R8-R10).

Every test runs against a tmp repo with a FAKE install contract: a shell script
that writes `{prefix}/bin/fakefr`. Nothing here installs a real `fr`, and the
operator's own is fingerprinted by the walk itself.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import click
import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.capacity.host_compute import host_compute
from fr.capacity.ledger import ledger_dir
from fr.cli import app
from fr.run.model import RunState, StepRecord, save_run_state
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import write_matrix_fragments
from tests.unit.compute_helpers import held
from tests.unit.shipped_env import defaults_root

runner = CliRunner()
RUN = "w1"
SPEC = f"{ARTIFACT_ROOT}/specs/s.md"
SPEC_REF = f"proj:{SPEC}"

INSTALL = """#!/bin/sh
prefix="$1"
mkdir -p "$prefix/bin"
cat > "$prefix/bin/fakefr" <<'EOS'
#!/bin/sh
if [ "$1" = "--version" ]; then echo "fakefr 1.2.3"; else echo "status in $(pwd)"; fi
EOS
chmod +x "$prefix/bin/fakefr"
echo "tools: $UV_TOOL_DIR $UV_TOOL_BIN_DIR"
echo fakefr
"""


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout


def _script(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _repo(
    tmp_path: Path,
    *,
    install: str | None = INSTALL,
    strategy: str = "candidate",
    rows: dict[str, str | None] | None = None,
) -> Path:
    """A committed repo: contract, spec, matrix, a run, and a scenario per row
    (`rows` maps row id -> scenario body, `None` for a row naming none)."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    if install is not None:
        path = root / ".fr" / "candidate-install"
        path.parent.mkdir()
        path.write_text(install)
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
    rows = {"ok": "echo fine", "bad": "echo broke; exit 3"} if rows is None else rows
    (root / f"{ARTIFACT_ROOT}/specs").mkdir(parents=True)
    (root / SPEC).write_text(f"# S\n\n## Verification\n\nstrategy: {strategy}\n")
    matrix_rows = []
    for rid, body in rows.items():
        row: dict[str, object] = {
            "id": rid,
            "capability": "c",
            "acceptance": f"{rid} works",
            "origin": [f"{SPEC_REF}#R1"],
            "status": "not-implemented",
        }
        if body is not None:
            _script(root, f"scenarios/{rid}.sh", body)
            row["scenario"] = f"scenarios/{rid}.sh"
        matrix_rows.append(row)
    (root / "docs/acceptance").mkdir(parents=True)
    write_matrix_fragments(
        root, yaml.safe_dump({"schema_version": 4, "org": "o", "repo": "proj", "rows": matrix_rows})
    )
    save_run_state(
        root,
        RunState(
            run=RUN,
            workflow="fr-goal@1",
            branch="b",
            started="2026-10-06T11:00:00+00:00",
            cursor="deliver",
            steps={
                "spec": StepRecord(
                    state="done", at="2026-10-06T12:00:00+00:00", emitted={"spec": SPEC}
                )
            },
        ),
    )
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "init", "--no-verify")
    return root


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home


def _walk(root: Path, *args: str, model: str | None = "m-1"):
    argv = ["verification", "walk", "--run", RUN, *args]
    if model is not None:
        argv += ["--model", model]
    return runner.invoke(app, argv, env={**os.environ, "FR_REPO_ROOT": str(root)})


def _logs(home: Path) -> list[Path]:
    return sorted((home / ".cache/fr/walks" / RUN).glob("*.log"))


def _header(log: Path) -> dict:
    text = log.read_text()
    return yaml.safe_load(text.split("---\n")[1])


def test_the_walk_refuses_a_repo_without_the_install_contract_naming_it(tmp_path: Path) -> None:
    root = _repo(tmp_path, install=None)

    result = _walk(root)

    assert result.exit_code == 2
    assert ".fr/candidate-install" in result.output


def test_the_walk_requires_a_model(tmp_path: Path) -> None:
    result = _walk(_repo(tmp_path), model=None)

    assert result.exit_code == 2
    # CI forces colour, and rich styles the option name inside its usage panel.
    assert "--model" in click.unstyle(result.output)


def test_a_passing_walk_installs_into_a_prefix_and_writes_the_log(
    tmp_path: Path, _home: Path
) -> None:
    root = _repo(tmp_path, rows={"ok": "echo fine; echo $FR_WALK_PREFIX > prefix.txt"})
    from fr.run.code_tree import code_tree

    result = _walk(root, "--harness", "claude-code")

    assert result.exit_code == 0, result.output
    (log,) = _logs(_home)
    header = _header(log)
    assert header["fr-walk"] == 1
    assert (header["run"], header["strategy"], header["harness"], header["model"]) == (
        RUN,
        "candidate",
        "claude-code",
        "m-1",
    )
    assert header["code_tree"] == code_tree(root)
    names = [s["name"] for s in header["steps"]]
    assert names == ["install", "smoke:fixture", "smoke:version", "smoke:status", "row:ok"]
    assert all(s["exit"] == 0 for s in header["steps"])
    text = log.read_text()
    assert "fakefr 1.2.3" in text  # the smoke ran the INSTALLED tool
    prefix = text.split("tools: ", 1)[1].split()[0]
    assert prefix.endswith("/uv-tools") and "fr-walk-" in prefix
    assert not prefix.startswith(str(root))  # outside the repo
    assert "fr-walk-" in text.split("tools: ", 1)[1].split()[1]  # UV_TOOL_BIN_DIR too
    # The repo is exactly as the walk found it: scenarios ran in a fixture copy.
    assert _git(root, "status", "--porcelain") == ""


def test_a_failing_scenario_exits_non_zero_and_is_in_the_log(tmp_path: Path, _home: Path) -> None:
    result = _walk(_repo(tmp_path))

    assert result.exit_code == 1
    steps = {s["name"]: s["exit"] for s in _header(_logs(_home)[0])["steps"]}
    assert steps["row:ok"] == 0 and steps["row:bad"] == 3
    assert "broke" in _logs(_home)[0].read_text()


def test_scenarios_run_on_the_installed_tool_in_a_fresh_fixture_copy(
    tmp_path: Path, _home: Path
) -> None:
    root = _repo(tmp_path, rows={"ok": 'fakefr status; test -d .git; echo "$FR_WALK_PREFIX"'})

    assert _walk(root).exit_code == 0

    text = _logs(_home)[0].read_text()
    assert "status in" in text and "work-ok" in text  # PATH has {bin}, cwd is the row's copy


def test_client_runs_scenarios_with_that_cwd(tmp_path: Path, _home: Path) -> None:
    client = tmp_path / "client"
    client.mkdir()
    root = _repo(tmp_path, rows={"ok": "pwd"})

    assert _walk(root, "--client", str(client)).exit_code == 0

    assert str(client.resolve()) in _logs(_home)[0].read_text()


def test_row_narrows_the_walk_and_an_unknown_row_is_refused(tmp_path: Path, _home: Path) -> None:
    root = _repo(tmp_path)

    assert _walk(root, "--row", "ok").exit_code == 0
    assert [s["name"] for s in _header(_logs(_home)[0])["steps"]][-1] == "row:ok"
    refused = _walk(root, "--row", "nope")
    assert refused.exit_code == 2 and "nope" in refused.output


def test_a_row_with_no_scenario_is_refused_by_id(tmp_path: Path) -> None:
    result = _walk(_repo(tmp_path, rows={"ok": "true", "unscripted": None}))

    assert result.exit_code == 2
    assert "unscripted" in result.output and "scenario" in result.output


def test_an_uncommitted_code_path_is_refused(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    (root / "extra.py").write_text("x = 1\n")

    result = _walk(root)

    assert result.exit_code == 2 and "extra.py" in result.output


def test_a_post_merge_strategy_has_nothing_to_walk(tmp_path: Path) -> None:
    result = _walk(_repo(tmp_path, strategy="live"))

    assert result.exit_code == 2 and "post-merge" in result.output


def test_an_install_that_touches_the_operators_fr_fails_loudly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _home: Path
) -> None:
    pinned = tmp_path / "operator" / "fr"
    pinned.parent.mkdir()
    pinned.write_text("#!/bin/sh\necho operator\n")
    monkeypatch.setenv("FR_HARNESS_FR", str(pinned))
    # An install that scribbles on the pinned fr (what an unisolated `uv tool
    # install` does to ~/.local/bin/fr).
    root = _repo(tmp_path, install=INSTALL + f'echo tampered >> "{pinned}"\necho fakefr\n')

    result = _walk(root)

    assert result.exit_code == 2
    assert "operator's own fr" in result.output.replace("\n", " ")
    # Review p3-r3: every step of that log passed, so the log itself must say
    # the operator's fr moved — or a later `deliver` would accept it.
    from fr.verification.walk import WalkOwed, check_walk_log, parse_walk_log

    log = parse_walk_log(_logs(_home)[0].read_text())
    assert ("operator-fr-unchanged", 1) in [(s.name, s.exit) for s in log.steps]
    problems = check_walk_log(log, WalkOwed(), log.code_tree, run=RUN)
    assert any("operator-fr-unchanged" in p for p in problems)
    assert not any(s.name.startswith("row:") for s in log.steps)  # stopped at the install


def test_a_scenario_that_touches_the_operators_fr_fails_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _home: Path
) -> None:
    """The guard runs at the end too: a row's scenario is a child as well."""
    pinned = tmp_path / "operator" / "fr"
    pinned.parent.mkdir()
    pinned.write_text("#!/bin/sh\necho operator\n")
    monkeypatch.setenv("FR_HARNESS_FR", str(pinned))
    root = _repo(tmp_path, rows={"ok": f'echo tampered >> "{pinned}"'})

    assert _walk(root, "--row", "ok").exit_code == 2

    from fr.verification.walk import parse_walk_log

    steps = parse_walk_log(_logs(_home)[0].read_text()).steps
    assert steps[-1].name == "operator-fr-unchanged" and steps[-1].exit != 0


def test_the_throwaway_prefix_is_removed_after_the_walk(tmp_path: Path, _home: Path) -> None:
    """Review p3-r8: the candidate install is throwaway — nothing stays behind."""
    root = _repo(tmp_path, rows={"ok": 'echo "prefix=$FR_WALK_PREFIX"'})

    assert _walk(root, "--row", "ok").exit_code == 0

    text = _logs(_home)[0].read_text()
    prefix = Path(text.split("prefix=", 1)[1].split("\n", 1)[0])
    assert prefix.name.startswith("fr-walk-") and not prefix.exists()


def test_the_candidate_never_sees_the_operators_identity_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _home: Path
) -> None:
    pinned = tmp_path / "operator-fr"
    pinned.write_text("#!/bin/sh\n")
    monkeypatch.setenv("FR_HARNESS_FR", str(pinned))
    root = _repo(tmp_path, rows={"ok": 'echo "pin=[$FR_HARNESS_FR]"'})

    assert _walk(root).exit_code == 0

    assert "pin=[]" in _logs(_home)[0].read_text()


# --- the log, judged ---------------------------------------------------------------


def test_check_walk_log_names_each_cause() -> None:
    from fr.acceptance.model import Row
    from fr.verification.walk import WalkLog, WalkOwed, WalkStep, check_walk_log

    def row(rid: str) -> Row:
        return Row(
            id=rid, capability="c", acceptance="a", origin=("p:x.md",), status="not-implemented"
        )

    steps = (
        WalkStep("install", 0, 1.0),
        WalkStep("smoke:version", 0, 0.1),
        WalkStep("smoke:status", 0, 0.1),
        WalkStep("row:a", 1, 0.1),
    )
    log = WalkLog("r", "candidate", "t" * 64, "h", "m", steps)
    owed = WalkOwed(rows=(row("a"), row("b")))

    problems = " | ".join(check_walk_log(log, owed, "u" * 64, run="r"))

    assert "code tree" in problems  # stale
    assert "'row:a' failed" in problems
    assert "'b' is not covered" in problems
    assert check_walk_log(log, WalkOwed(), "t" * 64, run="r") == ["step 'row:a' failed (exit 1)"]


def test_check_walk_log_refuses_another_runs_or_another_strategys_log() -> None:
    """Review p3-r2: a passing log of ANOTHER run, or of a strategy this run
    does not owe, is not this run's walk — the header must match both."""
    from fr.verification.walk import WalkLog, WalkOwed, WalkStep, check_walk_log

    steps = (
        WalkStep("install", 0, 1.0),
        WalkStep("smoke:version", 0, 0.1),
        WalkStep("smoke:status", 0, 0.1),
    )
    tree = "t" * 64
    owed = WalkOwed(run_strategy="candidate", strategy="candidate")

    assert (
        check_walk_log(WalkLog("r", "candidate", tree, "h", "m", steps), owed, tree, run="r") == []
    )
    other_run = " | ".join(
        check_walk_log(WalkLog("x", "candidate", tree, "h", "m", steps), owed, tree, run="r")
    )
    assert "run 'x'" in other_run
    other_strategy = " | ".join(
        check_walk_log(WalkLog("r", "client-live", tree, "h", "m", steps), owed, tree, run="r")
    )
    assert "strategy 'client-live'" in other_strategy and "'candidate'" in other_strategy


def test_walk_owed_names_the_rows_common_strategy(tmp_path: Path) -> None:
    """With no run-level strategy owed, the expected strategy is the owed rows'
    own (p3-r2)."""
    from fr.requirements import load_spec_matrix
    from fr.verification.rows import SpecVerification
    from fr.verification.spec_section import parse_section
    from fr.verification.walk import walk_owed

    root = _repo(tmp_path, strategy="live", rows={"ok": "true"})
    matrix, spec_ref = load_spec_matrix(root, SPEC)
    section = parse_section("## Verification\n\nstrategy: live\n- ok: candidate\n")
    owed = walk_owed(matrix, spec_ref, SpecVerification(root, section), root)

    assert owed.run_strategy is None and owed.strategy == "candidate"


def test_a_log_with_no_header_is_not_a_walk_log() -> None:
    from fr.verification.walk import WalkError, parse_walk_log

    with pytest.raises(WalkError, match="not a walk log"):
        parse_walk_log("all green, trust me\n")


def test_git_that_cannot_answer_is_a_refusal_not_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p3-r9: `code_tree` / `dirty_code_paths` raise GitUnavailableError."""
    import fr.run.code_tree as code_tree_mod
    from fr.git import GitUnavailableError

    def broken(_root: Path) -> list[str]:
        raise GitUnavailableError("`git status` failed: not a git repository")

    monkeypatch.setattr(code_tree_mod, "dirty_code_paths", broken)

    result = _walk(_repo(tmp_path))

    assert result.exit_code == 2
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert "refused" in result.output and "git status" in result.output


def test_p2_r7_a_default_the_repo_cannot_run_says_so_instead_of_naming_no_strategy(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path, install=None)
    (root / SPEC).write_text("# S\n\n## Verification\n\n- ok: none — covered\n")
    _git(root, "commit", "-qam", "no strategy line", "--no-verify")

    result = _walk(root)

    assert result.exit_code == 2
    assert "does not apply" in result.output and ".fr/candidate-install" in result.output
    assert "strategy: none" in result.output
    assert "names no strategy" not in result.output


# --- the walk's CPUs (spec 2026-12-batch-compute-admission R13) ---------------------

SHOW = 'echo "$1 cpus=$FR_COMPUTE_CPUS jobs=$CARGO_BUILD_JOBS hold=$FR_COMPUTE_HOLD"\n'
SEEN = 'cp "$FR_HOST_CACHE_DIR/compute.json" "$FR_HOST_CACHE_DIR/../seen-$1.json"\n'
SHOWING = INSTALL.replace("echo fakefr\n", f"set -- install\n{SHOW}{SEEN}echo fakefr\n")


def _budget(home: Path, budget: int) -> None:
    path = home / ".config" / "fr" / "compute.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(f"schema_version: 1\nbudget: {budget}\n")


def _holds(path: Path) -> list[dict]:
    return json.loads(path.read_text())["holds"]


def _ledger() -> Path:
    return ledger_dir() / "compute.json"


@pytest.mark.parametrize(("budget", "granted"), [(8, 2), (1, 1)])
def test_the_walk_holds_its_cpus_from_the_install_to_the_last_scenario(
    tmp_path: Path, _home: Path, budget: int, granted: int
) -> None:
    _budget(_home, budget)
    root = _repo(tmp_path, install=SHOWING, rows={"ok": f"set -- row\n{SHOW}{SEEN}"})

    result = _walk(root)

    assert result.exit_code == 0, result.output
    (during,) = _holds(tmp_path / "seen-install.json")
    assert _holds(tmp_path / "seen-row.json") == [during]  # one hold all the way
    assert (during["asked"], during["granted"], during["jobs"]) == (2, granted, 1)
    text = _logs(_home)[0].read_text()
    for step in ("install", "row"):
        assert f"{step} cpus={granted} jobs={granted} hold={during['id']}\n" in text
    assert host_compute().settle().holds == ()
    assert list((ledger_dir() / "compute").iterdir()) == []
    assert f"granted {granted} of {budget} CPUs" in result.stderr
    # the log is what it was: its header has no key and no step of the reservation
    assert set(_header(_logs(_home)[0])) == {
        *("fr-walk", "run", "strategy", "code_tree", "harness", "model", "steps"),
        *("manifest_source", "manifest_sha256"),
    }


def test_a_walk_inside_a_hold_takes_from_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _home: Path
) -> None:
    _budget(_home, 4)
    cap, outer = held(2)
    for name, value in outer.env.items():
        monkeypatch.setenv(name, value)
    root = _repo(tmp_path, install=SHOWING, rows={"ok": "true"})

    assert _walk(root).exit_code == 0

    inner = next(h for h in _holds(tmp_path / "seen-install.json") if h["id"] != outer.hold.id)
    assert (inner["parent"], inner["granted"]) == (outer.hold.id, 2)
    assert [h.id for h in cap.settle().holds] == [outer.hold.id]
    cap.end(outer)


def test_a_failed_install_and_a_refusal_midway_free_the_walks_cpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _home: Path
) -> None:
    root = _repo(tmp_path, install="#!/bin/sh\nexit 4\n")
    assert _walk(root).exit_code == 1
    assert host_compute().settle().holds == ()

    from fr.verification import walk

    def broken(*_a: object, **_kw: object) -> object:
        raise walk.WalkError("midway")

    monkeypatch.setattr(walk, "_run", broken)
    assert _walk(root).exit_code == 2
    assert host_compute().settle().holds == ()


def test_a_walk_that_gets_no_cpus_runs_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _home: Path
) -> None:
    _budget(_home, 1)
    root = _repo(tmp_path, install=SHOWING)
    cap, outer = held(1)
    monkeypatch.setenv("FR_COMPUTE_WAIT", "0")

    result = _walk(root)

    assert result.exit_code == 2
    assert "waited 0 s" in result.output  # the reason depends on the host's memory
    cap.end(outer)
    _ledger().write_text("no ledger")
    broken = _walk(root)
    assert broken.exit_code == 2 and "compute.json" in broken.output
    assert not (tmp_path / "seen-install.json").exists() and _logs(_home) == []


def _while_it_waits(monkeypatch: pytest.MonkeyPatch, change: Callable[[], None]) -> None:
    """Hold every CPU until the walk waits for one; then make *change* and free them."""
    cap, outer = held(1)
    real, pending = time.sleep, [change]

    def sleep(seconds: float) -> None:
        if pending and json.loads(_ledger().read_text())["waiters"]:
            pending.pop()()
            cap.end(outer)
        real(min(seconds, 0.01))

    monkeypatch.setattr(time, "sleep", sleep)


def _edit(root: Path) -> None:
    (root / "scenarios/ok.sh").write_text("#!/bin/sh\necho edited\n")


def _edit_and_commit(root: Path) -> None:
    _edit(root)
    _git(root, "commit", "-qam", "edited", "--no-verify")


def _delete_and_ignore(root: Path) -> None:
    """The scenario is gone, and git calls the checkout clean."""
    _git(root, "update-index", "--assume-unchanged", "scenarios/ok.sh")
    (root / "scenarios/ok.sh").unlink()


def _walk_one_row_less(root: Path) -> None:
    """The spec is no code, so the code tree stays the same."""
    with (root / SPEC).open("a") as spec:
        spec.write("- bad: none — covered\n")


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (_edit, "could not confirm, after it waited for its CPUs, what it read before"),
        (_edit_and_commit, "the code changed while the walk waited"),
        (_walk_one_row_less, "the strategy or the rows changed while the walk waited"),
        (_delete_and_ignore, "does not exist"),
    ],
)
def test_a_change_during_the_wait_stops_the_walk_before_anything_ran(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    _home: Path,
    change: Callable[[Path], None],
    why: str,
) -> None:
    """Review p2-r1: the log would vouch for HEAD while other code was installed and run."""
    _budget(_home, 1)
    root = _repo(tmp_path, install=SHOWING)
    _while_it_waits(monkeypatch, lambda: change(root))

    result = _walk(root)

    said = " ".join(result.output.split())
    assert result.exit_code == 2 and why in said and "nothing ran" in said, said
    assert not (tmp_path / "seen-install.json").exists() and _logs(_home) == []
    assert host_compute().settle().holds == ()


CANDIDATE = """\
verification: candidate
schema: 1
description: the shipped one's keys
when: pre-merge
driver: agent
install: .fr/candidate-install {prefix} {worktree}
scenario: "{scenario}"
source: worktree
"""


def test_a_manifest_that_changed_during_the_wait_stops_the_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _home: Path
) -> None:
    """l-tests-r7: the log names the manifest by its hash, so a comment counts too."""
    _budget(_home, 1)
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "candidate.yaml").write_text(CANDIDATE)
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "verifications")))
    root = _repo(tmp_path, install=SHOWING)

    def comment() -> None:
        with (shipped / "candidate.yaml").open("a") as manifest:
            manifest.write("# another file now\n")

    _while_it_waits(monkeypatch, comment)

    result = _walk(root)

    said = " ".join(result.output.split())
    assert result.exit_code == 2, said
    assert (
        "the strategy or the rows changed while the walk waited" in said and "nothing ran" in said
    )
    assert not (tmp_path / "seen-install.json").exists() and _logs(_home) == []


def test_a_walk_that_passed_ends_well_when_its_cpus_cannot_be_freed(
    tmp_path: Path, _home: Path
) -> None:
    _budget(_home, 1)
    root = _repo(tmp_path, rows={"ok": 'echo "no ledger" > "$FR_HOST_CACHE_DIR/compute.json"'})

    result = _walk(root)

    assert result.exit_code == 0, result.output
    assert len(_logs(_home)) == 1


def test_an_edit_undone_during_the_wait_does_not_stop_the_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _home: Path
) -> None:
    _budget(_home, 1)
    root = _repo(tmp_path)

    def edit_and_undo() -> None:
        _edit(root)
        _git(root, "checkout", "--", "scenarios/ok.sh")

    _while_it_waits(monkeypatch, edit_and_undo)

    assert _walk(root, "--row", "ok").exit_code == 0
    assert "fine" in _logs(_home)[0].read_text()


def test_a_walk_that_cannot_run_is_refused_without_waiting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _home: Path
) -> None:
    _budget(_home, 1)
    cap, outer = held(1)
    root = _repo(tmp_path, install=None)

    result = _walk(root)

    assert result.exit_code == 2 and ".fr/candidate-install" in result.output
    assert "waiting" not in result.output
    cap.end(outer)
