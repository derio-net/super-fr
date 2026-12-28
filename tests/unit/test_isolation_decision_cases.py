"""The shared behavioural table of the edit gate (review p2-r6).

`tests/fixtures/isolation-decision-cases.json` holds cases both engines must decide
identically: the switch's fallback order and blob compare, which file wins, the stealth
`-config` naming, the configuration-tree shape and the allowlist's self-protection. This
file drives the bash library with them; `packages/fr-harness-core/test/
decision-cases.test.ts` drives marker.ts with the same file. A logic edit to one engine
alone fails one of the two suites, where a test pinning strings alone would stay green.

Each switch case runs on both sides of S1's transition (spec 2026-11-28-s1-followups R7,
R8, R10), through a copy of the hook tree whose plugin.json names 9.1.0 or 9.2.0 — never
the repo's own plugin.json, whose version moves with the release.
"""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.unit import granted_world
from tests.unit.hooks_tree import ENDED_VERSION, hooks_tree, open_hooks, side_env

REPO_ROOT = Path(__file__).resolve().parents[2]
LIB_NAME = Path("lib") / "fr-isolation-decision.sh"
LIB = open_hooks() / LIB_NAME
CASES: dict[str, Any] = json.loads(
    (REPO_ROOT / "tests" / "fixtures" / "isolation-decision-cases.json").read_text()
)
NO_FR = {"PATH": "/usr/bin:/bin"}

pytestmark = [
    pytest.mark.skipif(shutil.which("git") is None, reason="needs git"),
    pytest.mark.own_artifacts,
]


def _bash(script: str, lib: Path = LIB) -> str:
    done = subprocess.run(
        ["bash", "-c", f'. "{lib}"; {script}'],
        capture_output=True,
        text=True,
        env=side_env(NO_FR),
        check=False,
    )
    return done.stdout


@pytest.fixture(scope="module")
def ended_lib(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return hooks_tree(tmp_path_factory.mktemp("ended"), ENDED_VERSION) / LIB_NAME


def _git(cwd: Path, *args: str, stdin: str | None = None) -> str:
    return subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=cwd,
        input=stdin,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _switch_ref(repo: Path, ref: str, path: list[str], settings: str | None) -> None:
    """*ref* -> an orphan commit whose tree holds *settings* at *path* (nothing when None)."""
    if settings is None:
        blob = _git(repo, "hash-object", "-w", "--stdin", stdin="other\n")
        tree = _git(repo, "mktree", stdin=f"100644 blob {blob}\tnotes.md\n")
    else:
        blob = _git(repo, "hash-object", "-w", "--stdin", stdin=settings)
        tree = _git(repo, "mktree", stdin=f"100644 blob {blob}\t{path[-1]}\n")
        for name in reversed(path[:-1]):
            tree = _git(repo, "mktree", stdin=f"040000 tree {tree}\t{name}\n")
    commit = _git(repo, "commit-tree", tree, "-m", "switch")
    _git(repo, "update-ref", ref, commit)


@pytest.mark.parametrize("side", ["open", "ended"])
@pytest.mark.parametrize("case", CASES["switch"], ids=lambda c: c["id"])
def test_switch(tmp_path: Path, case: dict[str, Any], side: str, ended_lib: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "remote", "add", "origin", "https://example.com/org/repo.git")
    if case["new"] is not None:
        _switch_ref(
            repo, "refs/remotes/origin/fr-config", [".fr", "settings.yaml"], case["new"]["settings"]
        )
    if case["old"] is not None:
        _switch_ref(repo, "refs/remotes/origin/fr", ["settings.yaml"], case["old"]["settings"])
    top = shlex.quote(str(repo))
    out = _bash(
        f"fr_git_resolve; r=0; e=0; q=0; "
        f"if _fr_read_switch {top}; then r=1; "
        f'_fr_switch_enabled "$_fr_switch" && [ "$_fr_live" -eq 1 ] '
        f'&& [ "$_fr_canon" = "placement: quiet" ] && q=1; fi; '
        f'_fr_placement_enabled {top} && e=1; echo "$r $e $q"',
        lib=LIB if side == "open" else ended_lib,
    ).split()
    want = case if side == "open" else case["ended"]
    assert out == [str(int(want[k])) for k in ("read", "enabled", "quiet")], case["id"]


@pytest.mark.parametrize("case", CASES["allowlist"], ids=lambda c: c["id"])
def test_allowlist(tmp_path: Path, case: dict[str, Any]) -> None:
    top = tmp_path.resolve()
    file = shlex.quote(f"{top}/{case['rel']}")
    out = _bash(
        f"_fr_allowlist_protected {shlex.quote(str(top))} {file} {shlex.quote(case['rel'])} "
        "&& echo 1 || echo 0"
    )
    assert out.strip() == str(int(case["protected"])), case["id"]


@pytest.mark.parametrize("case", CASES["config_tree"], ids=lambda c: c["id"])
def test_config_tree(case: dict[str, Any]) -> None:
    names = "\\n".join(n.replace("\\", "\\\\") for n in case["names"])
    out = _bash(f"printf '{names}\\n' | _fr_config_tree_ok {case['depth']} && echo 1 || echo 0")
    assert out.strip() == str(int(case["ok"])), case["id"]


@pytest.mark.parametrize("case", CASES["stealth_head"], ids=lambda c: c["id"])
def test_stealth_head(case: dict[str, Any]) -> None:
    args = " ".join(shlex.quote(case[k]) for k in ("clone", "branch", "head"))
    out = _bash(f"_fr_stealth_head_ok {args} && echo 1 || echo 0")
    assert out.strip() == str(int(case["ok"])), case["id"]


def test_every_category_has_cases() -> None:
    kinds = ("switch", "allowlist", "config_tree", "stealth_head", "granted")
    assert set(kinds) <= set(CASES)
    assert all(CASES[k] for k in kinds)


# ---------- granted: a Cloud worker's checkout (spec 2026-12-batch-cloud-worker-adoption) ---

_AMBIENT = ("CLAUDE_CODE_REMOTE", "CLAUDE_CODE_REMOTE_SESSION_ID", "KUBERNETES_SERVICE_HOST")


@pytest.fixture(scope="module")
def keys(tmp_path_factory: pytest.TempPathFactory) -> granted_world.Keys:
    return granted_world.Keys.make(tmp_path_factory.mktemp("keys"))


def _granted_shell(built: granted_world.Built, *, claude: bool) -> tuple[bool, str, str]:
    """(marker valid, drift reason, grant reason) from the shell library. `claude`: the entry
    script turns grants on after sourcing; otherwise (Hermes) only the environment says so."""
    env = {k: v for k, v in side_env(NO_FR).items() if k not in (*_AMBIENT, "FR_GRANTS_ACCEPTED")}
    env.update(built.env, GIT_CONFIG_NOSYSTEM="1")
    env["FR_PYTHON_CANDIDATES"] = shutil.which("python3") or "python3"
    if not claude:
        env["FR_GRANTS_ACCEPTED"] = "1"
    top = shlex.quote(str(built.root))
    file = shlex.quote(str(built.root / "work.txt"))
    done = subprocess.run(
        [
            "bash",
            "-c",
            f'. "{LIB}"; {"FR_GRANTS_ACCEPTED=1; " if claude else ""}'
            f"if fr_isolation_marker_valid {top}; then v=1; else v=0; fi; "
            f"d=$(fr_isolation_drift_reason {file}); r=$(fr_isolation_grant_reason {file}); "
            'printf "%s\\n%s\\n%s\\n" "$v" "$d" "$r"',
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    valid, drift, reason = (done.stdout.split("\n") + ["", "", ""])[:3]
    return valid == "1", drift, reason


def _granted_python(built: granted_world.Built) -> tuple[str | None, str | None]:
    from fr.isolation import granted
    from fr.isolation import marker as m

    data = m._read(built.root)
    if isinstance(data, str):
        return data, None
    if data.get("mode") != "granted":
        return m.marker_mode_holds(built.root, data) or "not granted", None
    return granted.held(built.root, data, built.env)


@pytest.mark.skipif(shutil.which("ssh-keygen") is None, reason="needs ssh-keygen")
@pytest.mark.parametrize("case", CASES["granted"], ids=lambda c: c["id"])
def test_granted(
    tmp_path: Path, case: dict[str, Any], keys: granted_world.Keys, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (*_AMBIENT, "FR_GRANTS_ACCEPTED"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    built = granted_world.build(case, keys, tmp_path)
    names = case.get("names")
    for name, value in built.env.items():
        monkeypatch.setenv(name, value)

    if built.keygen is not None:
        from fr.isolation import grant as g

        monkeypatch.setattr(g, "_ssh_keygen", lambda: str(built.keygen))
    py = {**case, **case.get("python", {})}
    authority, drift = _granted_python(built)
    assert (authority is None) == py["holds"], (case["id"], authority)
    if py["holds"]:
        assert (drift is not None) == py["drift"], (case["id"], drift)
    if py.get("names"):
        assert py["names"] in (authority or drift or ""), (case["id"], authority, drift)

    valid, drift_reason, reason = _granted_shell(built, claude=True)
    assert valid == case["holds"], (case["id"], reason)
    assert bool(drift_reason) == (case["holds"] and case["drift"]), (case["id"], drift_reason)
    if names:
        assert names in (drift_reason if case["holds"] else reason), (case["id"], reason)

    valid, drift_reason, reason = _granted_shell(built, claude=False)
    assert not valid and not drift_reason, case["id"]
    if case.get("marker", {}) is not None:
        assert "Claude Code" in reason, reason
    if built.lazy_mark is not None:
        assert not built.lazy_mark.exists(), built.lazy_mark.read_text()


def test_the_shell_drops_the_variables_python_drops() -> None:
    """p2-r5: the library's repository-selecting GIT_* list is `fr.git._REPO_ENV`."""
    from fr.git import _REPO_ENV

    out = _bash('printf "%s" "$_FR_GIT_REPO_ENV"')
    assert out.split() == list(_REPO_ENV)
