"""The `change-fragment` PR gate (spec 2026-09-26-version-bump-churn §3.B, §3.E, §7 items 3, 5).

Table-driven over synthetic git repos under `tmp_path` — never this checkout.
Each case commits a base on `main`, branches, applies an edit and commits a
head, then runs `scripts/check-change-fragment.py`'s `check(repo, "main")`.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "check-change-fragment.py"
spec = importlib.util.spec_from_file_location("check_change_fragment", SCRIPT)
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
sys.modules["check_change_fragment"] = gate
spec.loader.exec_module(gate)

BASE = "4.23.0"


def _lock(version: str, extra: str = "") -> str:
    return (
        "version = 1\n"
        "\n"
        "[[package]]\n"
        'name = "demo"\n'
        f'version = "{version}"\n'
        'source = { editable = "packages/demo" }\n'
        "\n"
        "[[package]]\n"
        'name = "requests"\n'
        'version = "2.31.0"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
        "\n"
        "[[package]]\n"
        'name = "super-fr-workspace"\n'
        f'version = "{version}"\n'
        'source = { editable = "." }\n'
        f"{extra}"
    )


def _seed(repo: Path) -> None:
    files = {
        "pyproject.toml": f'[project]\nname = "super-fr-workspace"\nversion = "{BASE}"\n',
        "packages/demo/pyproject.toml": f'[project]\nname = "demo"\nversion = "{BASE}"\n',
        "packages/demo/src/demo/__init__.py": 'FLOOR = ">=4.20.0,<5.0.0"\n',
        "packages/fr-opencode-plugin/package.json": json.dumps(
            {"name": "fr-opencode-plugin", "version": BASE}, indent=2
        )
        + "\n",
        "packages/fr-harness-core/package.json": json.dumps(
            {"name": "fr-harness-core", "version": BASE}, indent=2
        )
        + "\n",
        "packages/fr-omp-extension/package.json": json.dumps(
            {"name": "fr-omp-extension", "version": BASE}, indent=2
        )
        + "\n",
        "plugins/super-fr/.claude-plugin/plugin.json": json.dumps(
            {"name": "super-fr", "version": BASE}, indent=4
        )
        + "\n",
        ".claude-plugin/marketplace.json": json.dumps(
            {"plugins": [{"name": "super-fr", "version": BASE}]}, indent=4
        )
        + "\n",
        "uv.lock": _lock(BASE),
        "README.md": "# demo\n",
        ".changes/README.md": "# fragments\n",
        ".changes/old-fragment.yaml": "bump: patch\nsummary: an earlier PR\n",
    }
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GITHUB_HEAD_REF"):
        monkeypatch.delenv(var, raising=False)
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _seed(root)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "checkout", "-q", "-b", "feat/demo")
    return root


def _commit(repo: Path, edit: Callable[[Path], None]) -> None:
    edit(repo)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "head")


def _write(rel: str, text: str) -> Callable[[Path], None]:
    def edit(repo: Path) -> None:
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    return edit


def _all(*edits: Callable[[Path], None]) -> Callable[[Path], None]:
    def edit(repo: Path) -> None:
        for e in edits:
            e(repo)

    return edit


def _replace(rel: str, old: str, new: str) -> Callable[[Path], None]:
    def edit(repo: Path) -> None:
        path = repo / rel
        text = path.read_text()
        assert old in text, (rel, old)
        path.write_text(text.replace(old, new, 1))

    return edit


SRC = _write("packages/demo/src/demo/cli.py", "print('hi')\n")
FRAG_PATCH = _write(".changes/feat-demo.yaml", "bump: patch\nsummary: a demo change\n")
FRAG_MINOR = _write(".changes/feat-demo.yaml", "bump: minor\nsummary: a demo feature\n")
BUMP_ROOT = _replace("pyproject.toml", f'version = "{BASE}"', 'version = "4.24.0"')


def _add_member(version: str) -> Callable[[Path], None]:
    member = (
        "\n[[package]]\n"
        'name = "newpkg"\n'
        f'version = "{version}"\n'
        'source = { editable = "packages/newpkg" }\n'
    )
    return _all(
        _write(
            "packages/newpkg/pyproject.toml",
            f'[project]\nname = "newpkg"\nversion = "{version}"\n',
        ),
        _write("uv.lock", _lock(BASE, member)),
    )


CASES: list[tuple[str, Callable[[Path], None], list[str]]] = [
    ("bump-required path, no fragment", SRC, ["fragment"]),
    ("bump-required path, added fragment", _all(SRC, FRAG_PATCH), []),
    (
        "bump-required path, only a modified existing fragment",
        _all(SRC, _write(".changes/old-fragment.yaml", "bump: minor\nsummary: edited\n")),
        ["fragment"],
    ),
    (
        "bump-required path, invalid added fragment",
        _all(SRC, _write(".changes/feat-demo.yaml", "bump: huge\nsummary: s\n")),
        ["feat-demo.yaml", "bump"],
    ),
    ("root version changed, with a fragment", _all(SRC, FRAG_PATCH, BUMP_ROOT), ["pyproject.toml"]),
    (
        "plugin.json version changed",
        _all(
            FRAG_PATCH,
            _replace(
                "plugins/super-fr/.claude-plugin/plugin.json",
                f'"version": "{BASE}"',
                '"version": "4.24.0"',
            ),
        ),
        ["plugins/super-fr/.claude-plugin/plugin.json"],
    ),
    (
        "marketplace entry changed",
        _replace(".claude-plugin/marketplace.json", f'"version": "{BASE}"', '"version": "4.23.1"'),
        [".claude-plugin/marketplace.json"],
    ),
    (
        "opencode package.json changed",
        _replace(
            "packages/fr-opencode-plugin/package.json", f'"version": "{BASE}"', '"version": "5.0.0"'
        ),
        ["packages/fr-opencode-plugin/package.json"],
    ),
    ("uv.lock member line changed", _write("uv.lock", _lock("4.24.0")), ["uv.lock"]),
    (
        "uv.lock dependency-only change",
        _replace("uv.lock", 'version = "2.31.0"', 'version = "2.32.0"'),
        [],
    ),
    ("added workspace member at the base version", _all(_add_member(BASE), FRAG_PATCH), []),
    (
        "added workspace member at another version",
        _all(_add_member("0.1.0"), FRAG_PATCH),
        ["packages/newpkg/pyproject.toml", "uv.lock"],
    ),
    ("docs-only PR", _write("README.md", "# demo, reworded\n"), []),
    ("empty PR", lambda repo: None, []),
    (
        "floor added at the predicted version (minor)",
        _all(_write("packages/demo/src/demo/new.py", 'F = ">=4.24.0,<5.0.0"\n'), FRAG_MINOR),
        [],
    ),
    (
        "floor added, fragment predicts a different version (patch)",
        _all(_write("packages/demo/src/demo/new.py", 'F = ">=4.24.0,<5.0.0"\n'), FRAG_PATCH),
        ["packages/demo/src/demo/new.py", "4.24.0", "4.23.1"],
    ),
    (
        "floor at or below base",
        _all(_write("packages/demo/src/demo/new.py", 'F = ">=4.23.0,<5.0.0"\n'), FRAG_PATCH),
        [],
    ),
    (
        "historical floor reformatted, upper bound moved",
        _all(
            _write("packages/demo/src/demo/__init__.py", 'FLOOR = (\n    ">=4.20.0, <6.0.0"\n)\n'),
            FRAG_PATCH,
        ),
        [],
    ),
]


@pytest.mark.parametrize(("name", "edit", "needles"), CASES, ids=[c[0] for c in CASES])
def test_gate(repo: Path, name: str, edit: Callable[[Path], None], needles: list[str]) -> None:
    _commit(repo, edit)
    errors = gate.check(repo, "main")
    if not needles:
        assert errors == [], name
    else:
        assert errors, name
        blob = "\n".join(errors)
        for needle in needles:
            assert needle in blob, (name, needle, blob)


def test_version_is_compared_at_the_merge_base_not_the_base_tip(repo: Path) -> None:
    # main released after the branch point: the PR changed no version value.
    _commit(repo, _all(SRC, FRAG_PATCH))
    _git(repo, "checkout", "-q", "main")
    _commit(repo, _all(BUMP_ROOT, _write("uv.lock", _lock("4.24.0"))))
    _git(repo, "checkout", "-q", "feat/demo")
    assert gate.check(repo, "main") == []


def _base_without_the_new_packages(repo: Path) -> None:
    """The merge base predates fr-harness-core and fr-omp-extension: main lacks both."""
    _git(repo, "checkout", "-q", "main")
    _git(repo, "rm", "-q", "-r", "packages/fr-harness-core", "packages/fr-omp-extension")
    _git(repo, "commit", "-q", "-m", "base without the new packages")
    _git(repo, "checkout", "-q", "-b", "feat/two", "main")


def _add_the_packages(version: str) -> Callable[[Path], None]:
    return _all(
        *(
            _write(f"packages/{name}/package.json", json.dumps({"name": name, "version": version}))
            for name in ("fr-harness-core", "fr-omp-extension")
        )
    )


def test_surfaces_this_pr_adds_at_the_base_version_pass_though_absent_at_base(repo: Path) -> None:
    _base_without_the_new_packages(repo)
    _commit(repo, _all(_add_the_packages(BASE), FRAG_PATCH))
    assert gate.check(repo, "main") == []


def test_surfaces_this_pr_adds_at_another_version_are_refused(repo: Path) -> None:
    _base_without_the_new_packages(repo)
    _commit(repo, _all(_add_the_packages("9.9.9"), FRAG_PATCH))
    blob = "\n".join(gate.check(repo, "main"))
    assert "added at 9.9.9" in blob


def test_missing_fragment_failure_prints_the_fix(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(repo, SRC)
    assert gate.main(["main"], repo=repo) == 1
    err = capsys.readouterr().err
    assert "add .changes/feat-demo.yaml with bump: patch" in err
    assert "packages/demo/src/demo/cli.py" in err


def test_version_edit_failure_prints_the_fix(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(repo, _all(FRAG_PATCH, BUMP_ROOT))
    assert gate.main(["main"], repo=repo) == 1
    err = capsys.readouterr().err
    assert "revert the version edit — main assigns the number" in err


def test_a_passing_gate_exits_zero(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _commit(repo, _all(SRC, FRAG_PATCH))
    assert gate.main(["main"], repo=repo) == 0
    assert "ok" in capsys.readouterr().out


def test_usage_error_without_a_base_ref(capsys: pytest.CaptureFixture[str]) -> None:
    assert gate.main([]) == 2
    assert "usage" in capsys.readouterr().err


def test_the_gate_leaves_the_repo_untouched(repo: Path) -> None:
    _commit(repo, _all(SRC, FRAG_PATCH, BUMP_ROOT))
    before = (_git(repo, "rev-parse", "HEAD"), _git(repo, "status", "--porcelain"))
    gate.check(repo, "main")
    assert (_git(repo, "rev-parse", "HEAD"), _git(repo, "status", "--porcelain")) == before


def test_ci_change_fragment_job_runs_under_uv_managed_python() -> None:
    """gh#670: bare `python` needs the runner to alias 3.11+ (tomllib); uv makes it explicit."""
    import yaml

    ci = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())
    steps = ci["jobs"]["change-fragment"]["steps"]
    setup = next(
        (i for i, s in enumerate(steps) if str(s.get("uses", "")).startswith("astral-sh/setup-uv")),
        None,
    )
    run = next(
        (
            i
            for i, s in enumerate(steps)
            if "uv run --no-project python scripts/check-change-fragment.py" in s.get("run", "")
        ),
        None,
    )
    assert setup is not None, "change-fragment job has no astral-sh/setup-uv step"
    assert run is not None, "change-fragment job does not invoke the script via uv run"
    assert setup < run


def test_the_usage_lines_run_the_gate_the_way_ci_does() -> None:
    """gh#681: CI runs the gate under `uv run --no-project python`; a usage line
    that invokes the script directly runs it on whatever `python3` is on PATH."""
    text = SCRIPT.read_text()
    usage = [ln for ln in text.splitlines() if "check-change-fragment.py <base-ref>" in ln]
    assert usage, "the docstring and the argv error both carry a usage line"
    assert all("uv run --no-project python scripts/check-change-fragment.py" in u for u in usage)


# --- under quiet: the fragment is read on `origin/fr` by head branch (R54) -----------------

_MERGED_FROM_HEAD = gate.merged_from_head
QUIET_SWITCH = "schema: 1\nplacement: quiet\nforge:\n  labels: off\n"


@pytest.fixture(autouse=True)
def _no_actions_env(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    """No event, no run id, and a forge that knows no earlier merge (tests add some)."""
    for var in ("GITHUB_EVENT_PATH", "GITHUB_RUN_ID", "GITHUB_HEAD_REF", "GITHUB_REPOSITORY"):
        monkeypatch.delenv(var, raising=False)
    earlier: list[dict[str, object]] = []
    monkeypatch.setattr(
        gate,
        "merged_from_head",
        lambda _repo, head: [p for p in earlier if p["headRefName"] == head],
    )
    return earlier


FR_FRAGMENT = "schema_version: 1\nbump: {bump}\nsummary: {summary}\n"


def _orphan(origin: Path, branch: str, files: dict[str, str], work: Path) -> None:
    scratch = work / f"orphan-{branch}"
    scratch.mkdir()
    _git(scratch, "init", "-q", "-b", branch)
    for rel, text in files.items():
        (scratch / rel).parent.mkdir(parents=True, exist_ok=True)
        (scratch / rel).write_text(text)
    _git(scratch, "add", "-A")
    _git(scratch, "commit", "-q", "-m", f"seed {branch}")
    _git(scratch, "push", "-q", str(origin), branch)


def _quiet(
    repo: Path, tmp_path: Path, fragments: dict[str, str] | None, *, fetch_fr: bool = True
) -> None:
    """Make *repo* a clone of a quiet repo: a bare origin with `main`, `fr-config` (the
    switch) and `fr` (the feature roots in *fragments*, branch -> fragment text), fetched."""
    from fr.artifacts.paths import KIND_DIRS

    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(repo, "remote", "add", "origin", str(origin))
    _git(repo, "push", "-q", "origin", "main")
    _orphan(origin, "fr-config", {".fr/settings.yaml": QUIET_SWITCH}, tmp_path)
    files = {"README.md": "fr\n"}
    for branch, text in (fragments or {}).items():
        fid = gate.changes.fragment_id(branch)
        files[f"features/{fid}/{KIND_DIRS['change']}/{fid}.yaml"] = text
    _orphan(origin, "fr", files, tmp_path)
    refs = [
        "+refs/heads/main:refs/remotes/origin/main",
        "+refs/heads/fr-config:refs/remotes/origin/fr-config",
    ]
    if fetch_fr:
        refs.append("+refs/heads/fr:refs/remotes/origin/fr")
    _git(repo, "fetch", "-q", "origin", *refs)


def _detached(repo: Path, monkeypatch: pytest.MonkeyPatch, head: str = "feat/demo") -> None:
    """As CI checks a PR out: a detached HEAD, the head branch named by the environment."""
    _git(repo, "checkout", "-q", "--detach")
    monkeypatch.setenv("GITHUB_HEAD_REF", head)


def test_quiet_passes_when_the_feature_root_holds_the_fragment(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {"feat/demo": FR_FRAGMENT.format(bump="patch", summary="a change")})
    _detached(repo, monkeypatch)
    assert gate.check(repo, "main") == []


def test_only_the_gates_forge_read_carries_the_forge_credential(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2109: the gate's git reads run without the token; its `gh` read still has it."""
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {"feat/demo": FR_FRAGMENT.format(bump="patch", summary="a change")})
    _detached(repo, monkeypatch)
    monkeypatch.setattr(gate, "merged_from_head", _MERGED_FROM_HEAD)
    monkeypatch.setenv("GH_TOKEN", "secret")
    seen: list[tuple[str, bool]] = []
    real = subprocess.run

    def spy(cmd: list[str], **kw: Any) -> Any:
        env = kw.get("env")
        seen.append((cmd[0], "GH_TOKEN" in (os.environ if env is None else env)))
        return subprocess.CompletedProcess(cmd, 0, "[]", "") if cmd[0] == "gh" else real(cmd, **kw)

    monkeypatch.setattr(subprocess, "run", spy)
    assert gate.check(repo, "main") == []
    assert set(seen) == {("git", False), ("gh", True)}


def test_quiet_fails_naming_fr_change_add_when_it_does_not(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {})
    _detached(repo, monkeypatch)
    errors = gate.check(repo, "main")
    assert errors and "fr change add" in "\n".join(errors)
    assert ".changes/" not in "\n".join(errors)


def test_quiet_reads_the_fragment_of_the_pr_head_branch_not_another(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {"feat/other": FR_FRAGMENT.format(bump="patch", summary="x")})
    _detached(repo, monkeypatch)
    assert gate.check(repo, "main")  # feat/demo has none
    _detached(repo, monkeypatch, head="feat/other")  # the fork case: `fr change add --branch`
    assert gate.check(repo, "main") == []


def test_quiet_floors_name_the_release_the_fragment_predicts(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    floor = _write("packages/demo/src/demo/new.py", 'F = ">=4.24.0,<5.0.0"\n')
    _commit(repo, floor)
    _quiet(repo, tmp_path, {"feat/demo": FR_FRAGMENT.format(bump="patch", summary="x")})
    _detached(repo, monkeypatch)
    blob = "\n".join(gate.check(repo, "main"))
    assert "4.24.0" in blob and "4.23.1" in blob
    # a minor fragment predicts 4.24.0
    _quiet_fragment_to(tmp_path, "feat/demo", FR_FRAGMENT.format(bump="minor", summary="x"))
    _git(repo, "fetch", "-q", "origin", "+refs/heads/fr:refs/remotes/origin/fr")
    assert gate.check(repo, "main") == []


def _quiet_fragment_to(tmp_path: Path, branch: str, text: str) -> None:
    from fr.artifacts.paths import KIND_DIRS

    fid = branch.replace("/", "__")
    scratch = tmp_path / "orphan-fr"
    path = scratch / f"features/{fid}/{KIND_DIRS['change']}/{fid}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    _git(scratch, "add", "-A")
    _git(scratch, "commit", "-q", "-m", "fragment")
    _git(scratch, "push", "-q", str(tmp_path / "origin.git"), "fr")


def test_quiet_without_origin_fr_fetched_exits_two_naming_the_fetch(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {}, fetch_fr=False)
    _detached(repo, monkeypatch)
    assert gate.main(["main"], repo=repo) == 2
    assert "git fetch origin fr" in capsys.readouterr().err


def test_quiet_rejects_an_invalid_fragment(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {"feat/demo": FR_FRAGMENT.format(bump="huge", summary="x")})
    _detached(repo, monkeypatch)
    assert "bump" in "\n".join(gate.check(repo, "main"))


def test_under_a_repo_switch_the_diff_rule_is_unchanged(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {})
    _git(repo, "update-ref", "-d", "refs/remotes/origin/fr-config")  # no switch: `repo`
    _detached(repo, monkeypatch)
    assert "fragment" in "\n".join(gate.check(repo, "main"))
    _git(repo, "checkout", "-q", "feat/demo")
    _commit(repo, FRAG_PATCH)
    _detached(repo, monkeypatch)
    assert gate.check(repo, "main") == []


def test_the_script_copy_of_the_switch_reader_agrees_with_fr(tmp_path: Path) -> None:
    """The job runs with no project, so the script reads the switch itself; fr's own reader
    answers the same on the same bytes."""
    from fr.placement.quiet import parse_switch_text

    for text in (QUIET_SWITCH, "schema: 1\nplacement: repo\n", "schema: 1\n",
                 "# placement: quiet\nschema: 1\n"):  # fmt: skip
        fr_says = parse_switch_text(text) is not None
        assert gate.names_quiet(text) is fr_says, text


# p5-r1: a fork's PR reads the fragment filed under `<owner>:<branch>`, never a branch here.


def _fork_event(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner: str = "alice") -> None:
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {
        "head": {"ref": "feat/demo", "user": {"login": owner},
                 "repo": {"full_name": f"{owner}/demo"}},
        "base": {"ref": "main", "repo": {"full_name": "org/demo"}},
    }}))  # fmt: skip
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))


def test_a_fork_pr_named_like_a_branch_here_does_not_pass_on_its_fragment(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {"feat/demo": FR_FRAGMENT.format(bump="patch", summary="here")})
    _detached(repo, monkeypatch)
    _fork_event(tmp_path, monkeypatch)
    blob = "\n".join(gate.check(repo, "main"))
    assert "--branch alice:feat/demo" in blob


def test_a_fork_pr_passes_on_the_fragment_a_maintainer_filed_for_it(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {"alice:feat/demo": FR_FRAGMENT.format(bump="patch", summary="f")})
    _detached(repo, monkeypatch)
    _fork_event(tmp_path, monkeypatch)
    assert gate.check(repo, "main") == []


# p5-r2: a fragment the previous PR from a reused head wrote is not this PR's.


def test_a_reused_head_does_not_pass_on_the_earlier_prs_fragment(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    _no_actions_env: list[dict[str, object]],
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {"feat/demo": FR_FRAGMENT.format(bump="patch", summary="old")})
    _detached(repo, monkeypatch)
    later = "2999-01-01T00:00:00Z"  # merged after the fragment was written
    _no_actions_env.append(
        {"number": 1, "headRefName": "feat/demo", "isCrossRepository": False, "mergedAt": later}
    )
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    blob = "\n".join(gate.check(repo, "main"))
    assert "previous PR from this head" in blob and "gh run rerun 42 --failed" in blob
    _no_actions_env[0]["mergedAt"] = "2000-01-01T00:00:00Z"  # merged before it: fresh
    assert gate.check(repo, "main") == []


def test_an_earlier_fork_merge_does_not_stale_a_branch_here(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    _no_actions_env: list[dict[str, object]],
) -> None:
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {"feat/demo": FR_FRAGMENT.format(bump="patch", summary="mine")})
    _detached(repo, monkeypatch)
    _no_actions_env.append({"number": 1, "headRefName": "feat/demo", "isCrossRepository": True,
                            "headRepositoryOwner": {"login": "bob"},
                            "mergedAt": "2999-01-01T00:00:00Z"})  # fmt: skip
    assert gate.check(repo, "main") == []


def test_quiet_exits_two_when_git_cannot_list_origin_fr(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A listing git cannot give is no missing fragment (lens l-errors-r3)."""
    _commit(repo, SRC)
    _quiet(repo, tmp_path, {"feat/demo": FR_FRAGMENT.format(bump="patch", summary="x")})
    _detached(repo, monkeypatch)

    def broken(*_: object) -> None:
        raise gate.changes.GitReadError("`git ls-tree -r` failed: fatal: broken")

    monkeypatch.setattr(gate.changes, "fragment_path_at", broken)
    assert gate.main(["main"], repo=repo) == 2
    assert "could not be read" in capsys.readouterr().err
