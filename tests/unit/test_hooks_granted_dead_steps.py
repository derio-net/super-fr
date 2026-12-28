"""A grant check whose steps die never opens a gate (p2-r9, p2-r10).

Authority needs a positive proof from every step. Each step of the shell check is killed in
turn, with SIGKILL and SIGTERM, through stubs for git, python3 and ssh-keygen that kill
themselves (the step) or their parent (the check subshell, or the quiet step running as its
own job). The grant is expired, or the checkout has drifted, so a hook that read a dead step as
a pass would open what the same hook refuses with every step alive. The answer must be the
one the hook gives with no kill. Every hook runs under each bash found (/bin/bash 3.2 on
macOS, bash 5). Stubs, TMPDIR and every writable PATH entry live in the test's temp dir.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.unit import granted_world
from tests.unit.hooks_tree import open_hooks, side_env

REAL = {name: shutil.which(name) for name in ("git", "python3", "ssh-keygen", "jq", "awk")}
pytestmark = [
    pytest.mark.skipif(any(v is None for v in REAL.values()), reason="needs git, python3, jq"),
    pytest.mark.own_artifacts,
]

HOOKS = open_hooks()
CASE = {c["id"]: c for c in granted_world.CASES["granted"]}


def _bashes() -> list[str]:
    found: dict[str, str] = {}
    for path in ("/bin/bash", shutil.which("bash") or "", "/opt/homebrew/bin/bash"):
        if path and os.access(path, os.X_OK):
            version = subprocess.run(
                [path, "-c", "echo ${BASH_VERSINFO[0]}"], capture_output=True, text=True
            ).stdout.strip()
            found.setdefault(version, path)
    return [found[v] for v in sorted(found)]


BASHES = _bashes()

# (step, tool, what its arguments hold, who dies)
STEPS = [
    ("fetched-ref", "git", "show-ref --verify --hash refs/remotes/origin/fr-config", "self"),
    ("own-ref", "git", "show-ref --verify --hash refs/fr/worker-signers", "self"),
    ("list-tree", "git", "ls-tree", "self"),
    ("list-blob", "git", "cat-file blob", "self"),
    ("switch-origin", "git", "config --get remote.origin.url", "self"),
    ("switch-read", "git", "fr-config:.fr/settings.yaml", "self"),
    ("quiet-step", "git", "config --get remote.origin.url", "parent"),
    ("origin-url", "git", "remote get-url --all origin", "self"),
    ("origin-raw", "git", "config --get-all remote.origin.url", "self"),
    ("head-branch", "git", "symbolic-ref --quiet HEAD", "self"),
    ("git-dirs", "git", "rev-parse --git-dir --git-common-dir", "self"),
    ("helper", "python3", "fr-worker-grant", "self"),
    ("verify", "ssh-keygen", "-Y verify", "self"),
    ("check-subshell", "git", "remote get-url --all origin", "parent"),
    ("check-subshell-helper", "python3", "fr-worker-grant", "parent"),
]
# Steps that run only once the grant gives authority: killed in a drifted checkout.
DRIFT_STEPS = [
    ("head-branch", "git", "symbolic-ref --quiet HEAD", "self"),
    ("head", "git", "rev-parse --verify --quiet HEAD^{commit}", "self"),
    ("known", "git", "cat-file -e", "self"),
    ("ancestor", "git", "merge-base --is-ancestor", "self"),
    ("verify", "ssh-keygen", "-Y verify", "self"),
    ("check-subshell", "git", "merge-base --is-ancestor", "parent"),
]
STUB = """#!/bin/sh
hit=0
case " $* " in *"$FR_STUB_MATCH"*) hit=1 ;; esac
if [ -n "${FR_STUB_END:-}" ]; then
  case " $* " in *" $FR_STUB_MATCH ") hit=1 ;; *) hit=0 ;; esac
fi
if [ "$hit" = 1 ] && [ "$FR_STUB_TOOL" = "{tool}" ]; then
  echo call >> "$FR_STUB_MARK"  # one line per call: the count is the call's number
  n=$(wc -l < "$FR_STUB_MARK")
  if [ -z "${FR_STUB_NTH:-}" ] || [ "$n" -eq "$FR_STUB_NTH" ]; then
    echo fired > "$FR_STUB_MARK.fired"
    if [ "$FR_STUB_WHO" = parent ]; then kill -"$FR_STUB_SIG" "$PPID"; exit 1; fi
    kill -"$FR_STUB_SIG" $$
  fi
fi
exec "{real}" "$@"
"""
# The approval guard matches a command with awk. macOS awk can crash at exit (status 139,
# a host fault outside fr), which reads as "no match" before the grant is ever judged. This
# stub runs the host's awk again after such a crash, on the same input, and passes on only
# the output of the run it returns; every other status is passed through unchanged.
AWK = """#!/bin/sh
in=$(mktemp) && out=$(mktemp) || exit 2
cat > "$in"
for try in 1 2 3 4 5; do
  "{real}" "$@" < "$in" > "$out"; rc=$?
  [ "$rc" -eq 139 ] || break
done
cat "$out"
rm -f "$in" "$out"
exit "$rc"
"""


@pytest.fixture(scope="module")
def keys(tmp_path_factory: pytest.TempPathFactory) -> granted_world.Keys:
    return granted_world.Keys.make(tmp_path_factory.mktemp("keys"))


def _stubs(where: Path) -> dict[str, str]:
    bin_dir = where / "bin"
    bin_dir.mkdir()
    for tool in ("git", "python3", "ssh-keygen"):
        stub = bin_dir / tool
        stub.write_text(STUB.replace("{tool}", tool).replace("{real}", str(REAL[tool])))
        stub.chmod(0o755)
    (bin_dir / "awk").write_text(AWK.replace("{real}", str(REAL["awk"])))
    (bin_dir / "awk").chmod(0o755)
    tmp = where / "tmp"
    tmp.mkdir()
    return {
        "PATH": f"{bin_dir}:/usr/bin:/bin",
        "TMPDIR": str(tmp),
        "FR_GIT_CANDIDATES": str(bin_dir / "git"),
        "FR_PYTHON_CANDIDATES": str(bin_dir / "python3"),
        "FR_SSH_KEYGEN_CANDIDATES": str(bin_dir / "ssh-keygen"),
        "FR_JQ_CANDIDATES": str(REAL["jq"]),
    }


def _decide(
    bash: str, hook: str, built: granted_world.Built, where: Path, extra: dict[str, str]
) -> str:
    """'deny' or 'allow', from the real hook entry script."""
    return "deny" if _answer(bash, hook, built, where, extra) else "allow"


def _answer(
    bash: str, hook: str, built: granted_world.Built, where: Path, extra: dict[str, str]
) -> str:
    """The real hook entry script's output: empty when it allows."""
    root = str(built.root)
    payload: dict[str, Any] = {
        "edit": {"tool_name": "Edit", "tool_input": {"file_path": f"{root}/work.txt"}},
        "shell": {
            "session_id": "sess-1",
            "cwd": root,
            "tool_name": "Bash",
            "tool_input": {"command": "git status"},
        },
        "approval": {
            "session_id": "fresh",
            "cwd": root,
            "tool_name": "Bash",
            "tool_input": {"command": "gh pr merge 5 --squash"},
        },
    }[hook]
    script = {
        "edit": "fr-isolation-required.sh",
        "shell": "fr-isolation-guard.sh",
        "approval": "fr-approval-guard.sh",
    }[hook]
    env = {k: v for k, v in side_env().items() if not k.startswith(("CLAUDE_CODE", "FR_", "GIT_"))}
    env.update(built.env, GIT_CONFIG_NOSYSTEM="1")
    env.update(FR_SENTINEL_DIR=str(where / "sentinels"), FR_SESSIONS_DIR=str(where / "sessions"))
    env.update(extra)
    done = subprocess.run(
        [bash, str(HOOKS / script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def _setup(case: str, keys: granted_world.Keys, where: Path) -> tuple[granted_world.Built, dict]:
    built = granted_world.build(CASE[case], keys, where / "w")
    (where / "sentinels").mkdir()
    (where / "sentinels" / "sess-1.json").write_text(
        json.dumps({"repo_root": str(built.root), "skill": "fr-goal"})
    )
    stubs = _stubs(where)
    return built, stubs


def _killed(
    bash: str,
    hook: str,
    case: str,
    step: tuple[str, str, str, str],
    sig: str,
    keys: granted_world.Keys,
    where: Path,
) -> None:
    built, stubs = _setup(case, keys, where)
    alive = _decide(bash, hook, built, where, stubs)
    mark = where / "killed"
    _, tool, match, who = step
    kill = {
        **stubs,
        "FR_STUB_TOOL": tool,
        "FR_STUB_MATCH": match,
        "FR_STUB_WHO": who,
        "FR_STUB_SIG": sig,
        "FR_STUB_MARK": str(mark),
    }
    dead = _decide(bash, hook, built, where, kill)
    assert Path(f"{mark}.fired").exists(), f"the kill of {step[0]} never fired"
    assert dead == alive, f"{step[0]} killed by SIG{sig} ({who}): {hook} said {dead}"
    leftovers = list((where / "tmp").iterdir())
    assert not [p for p in leftovers if p.name.startswith("fr-grant.")], leftovers


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize("sig", ["KILL", "TERM"])
@pytest.mark.parametrize("step", STEPS, ids=lambda s: s[0])
def test_a_dead_step_never_opens_the_edit_guard(
    tmp_path: Path, keys: granted_world.Keys, step: tuple, sig: str, bash: str
) -> None:
    _killed(bash, "edit", "expired", step, sig, keys, tmp_path)


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize("sig", ["KILL", "TERM"])
@pytest.mark.parametrize("hook", ["shell", "approval"])
@pytest.mark.parametrize(
    "step",
    [s for s in STEPS if s[3] == "parent" or s[0] in ("helper", "verify")],
    ids=lambda s: s[0],
)
def test_a_dead_check_never_counts_as_a_held_grant(
    tmp_path: Path, keys: granted_world.Keys, step: tuple, hook: str, sig: str, bash: str
) -> None:
    _killed(bash, hook, "expired", step, sig, keys, tmp_path)


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize("sig", ["KILL", "TERM"])
@pytest.mark.parametrize("case", ["other-branch", "head-not-descended"])
@pytest.mark.parametrize("step", DRIFT_STEPS, ids=lambda s: s[0])
def test_a_dead_drift_step_never_allows_an_edit(
    tmp_path: Path, keys: granted_world.Keys, step: tuple, case: str, sig: str, bash: str
) -> None:
    if case == "other-branch" and step[0] in ("known", "ancestor", "head", "check-subshell"):
        pytest.skip("branch drift is answered before ancestry is read")
    _killed(bash, "edit", case, step, sig, keys, tmp_path)


def test_a_repo_placement_with_a_dead_quiet_step_is_refused(
    tmp_path: Path, keys: granted_world.Keys
) -> None:
    """p2-r10: the quiet step must answer `quiet`; its death is no answer."""
    _killed(
        BASHES[0],
        "edit",
        "repo-placement",
        ("quiet-step", "git", "config --get remote.origin.url", "parent"),
        "TERM",
        keys,
        tmp_path,
    )


# How many mode reads and toplevel lookups the edit guard makes in a drifted granted
# checkout, with nothing killed (the guard's answer is computed once, p2-r11).
GATE_CALLS = {
    ("mode", "other-branch"): 1,
    ("mode", "head-not-descended"): 1,
    ("toplevel", "other-branch"): 1,
    ("toplevel", "head-not-descended"): 1,
}


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize("sig", ["KILL", "TERM"])
@pytest.mark.parametrize("nth", [1, 2])
@pytest.mark.parametrize(
    "read",
    [("mode", "python3", "mode"), ("toplevel", "git", "rev-parse --show-toplevel")],
    ids=lambda r: r[0],
)
@pytest.mark.parametrize("case", ["other-branch", "head-not-descended"])
def test_a_dead_read_around_the_check_never_allows_a_drifted_edit(
    tmp_path: Path,
    keys: granted_world.Keys,
    case: str,
    read: tuple[str, str, str],
    nth: int,
    sig: str,
    bash: str,
) -> None:
    """p2-r11: the edit gate needs the answer "holds, no drift". Killing the gate's first or
    second mode read or toplevel lookup (the second used to be the drift reason's own, whose
    silence read as "no drift") never allows an edit, and the refusal names the drift or
    says it cannot be told."""
    built, stubs = _setup(case, keys, tmp_path)
    mark = tmp_path / "killed"
    _, tool, match = read
    kill = {
        **stubs,
        "FR_STUB_TOOL": tool,
        "FR_STUB_MATCH": match,
        "FR_STUB_SIG": sig,
        "FR_STUB_WHO": "self",
        "FR_STUB_NTH": str(nth),
        "FR_STUB_MARK": str(mark),
        **({"FR_STUB_END": "1"} if read[0] == "mode" else {}),
    }
    reason = _answer(bash, "edit", built, tmp_path, kill)
    calls = len(mark.read_text().splitlines()) if mark.exists() else 0
    fired = Path(f"{mark}.fired").exists()
    assert reason, f"{read[0]} read {nth} killed by SIG{sig}: the drifted edit was allowed"
    # p2-r12: the kill fires, or the code makes fewer such calls than `nth`, exactly as many
    # as it makes with nothing killed.
    expected = GATE_CALLS[(read[0], case)]
    if nth <= expected:
        assert fired, f"{read[0]} call {nth} of {expected} was never killed"
    else:
        assert not fired and calls == expected, (calls, expected)
    assert any(w in reason for w in ("branch drift", "does not descend", "cannot be told")), reason


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize("sig", ["KILL", "TERM"])
def test_a_dead_later_lookup_never_allows_an_edit_without_authority(
    tmp_path: Path, keys: granted_world.Keys, sig: str, bash: str
) -> None:
    """p2-r13: a granted checkout whose grant gives no authority falls through to the
    not-fr-enabled and allowlist rules; a lookup there that dies still refuses."""
    built, stubs = _setup("expired", keys, tmp_path)
    mark = tmp_path / "killed"
    kill = {
        **stubs,
        "FR_STUB_TOOL": "git",
        "FR_STUB_MATCH": "rev-parse --show-toplevel",
        "FR_STUB_SIG": sig,
        "FR_STUB_WHO": "self",
        "FR_STUB_NTH": "2",
        "FR_STUB_MARK": str(mark),
    }
    assert _decide(bash, "edit", built, tmp_path, kill) == "deny"
    assert Path(f"{mark}.fired").exists(), "the second toplevel lookup was never killed"
