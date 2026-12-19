"""`scripts/release_guard.py` (spec 2026-11-29-release-app-hardening-2 R7-R9).

The guard decides from recorded API answers: the tests hand `decide` a fake reader.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.own_artifacts

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "release_guard.py"
REPO = "org/repo"
MAIN = "refs/heads/main"
ENV_PATH = f"repos/{REPO}/environments/release"
POLICIES_PATH = f"{ENV_PATH}/deployment-branch-policies"


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("release_guard_under_test", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()

GOOD_ENV = {
    "name": "release",
    "can_admins_bypass": False,
    "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True},
}
GOOD_POLICIES = {"total_count": 1, "branch_policies": [{"name": "main", "type": "branch"}]}


def _reader(env: Any = (200, GOOD_ENV), policies: Any = (200, GOOD_POLICIES)) -> Any:
    calls: list[str] = []

    def read(path: str) -> tuple[int, Any]:
        calls.append(path)
        answer = env if path == ENV_PATH else policies
        if isinstance(answer, Exception):
            raise answer
        return answer  # type: ignore[no-any-return]

    read.calls = calls  # type: ignore[attr-defined]
    return read


def _policies(*items: dict[str, str]) -> tuple[int, Any]:
    return 200, {"total_count": len(items), "branch_policies": list(items)}


def test_a_ref_other_than_main_is_refused_before_any_read() -> None:
    read = _reader()
    verdict = guard.decide("refs/heads/feat/x", REPO, read)
    assert verdict is not None
    assert "refs/heads/feat/x" in verdict and "main" in verdict
    assert read.calls == []


def test_a_missing_environment_is_refused_naming_the_setup_script() -> None:
    verdict = guard.decide(MAIN, REPO, _reader(env=(404, {"message": "Not Found"})))
    assert verdict is not None
    assert "scripts/setup-release-app.sh" in verdict
    assert "protected environment" in verdict


@pytest.mark.parametrize(
    "policy",
    [
        None,
        {"protected_branches": True, "custom_branch_policies": False},
        {"protected_branches": True, "custom_branch_policies": True},  # l-tests-r1
    ],
)
def test_an_environment_not_limited_to_custom_branches_is_refused(policy: Any) -> None:
    env = {**GOOD_ENV, "deployment_branch_policy": policy}
    verdict = guard.decide(MAIN, REPO, _reader(env=(200, env)))
    assert verdict is not None and "scripts/setup-release-app.sh" in verdict


@pytest.mark.parametrize("bypass", [True, None, "absent"])
def test_an_environment_admins_can_bypass_is_refused(bypass: Any) -> None:
    """l-tests-r1: only an explicit `false` passes; `true`, `null` and a missing key refuse."""
    env = {k: v for k, v in GOOD_ENV.items() if k != "can_admins_bypass"}
    if bypass != "absent":
        env["can_admins_bypass"] = bypass
    verdict = guard.decide(MAIN, REPO, _reader(env=(200, env)))
    assert verdict is not None and "bypass" in verdict


# ---------------------------------------------- the real reader (lens l-tests-r2)


def _gh(monkeypatch: pytest.MonkeyPatch, stdout: str, *, code: int = 0,
        stderr: str = "") -> list[list[str]]:  # fmt: skip
    """`subprocess.run` answering *stdout* for `gh api --include`; the argv recorded."""
    import subprocess

    seen: list[list[str]] = []

    def run(argv: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        seen.append(list(argv))
        return subprocess.CompletedProcess(argv, code, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(guard.subprocess, "run", run)
    return seen


@pytest.mark.parametrize("nl", ["\r\n", "\n"], ids=["crlf", "lf"])
def test_gh_read_parses_the_status_and_body_with_either_line_ending(
    monkeypatch: pytest.MonkeyPatch, nl: str
) -> None:
    out = nl.join(["HTTP/2.0 200 OK", "Content-Type: application/json", "", '{"name": "release"}'])
    seen = _gh(monkeypatch, out)
    assert guard.gh_read(ENV_PATH) == (200, {"name": "release"})
    assert seen == [["gh", "api", "--include", ENV_PATH]]


def test_gh_read_a_404_with_a_json_body_reads_as_a_missing_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out = 'HTTP/2.0 404 Not Found\r\nContent-Type: application/json\r\n\r\n{"message":"Not Found"}'
    _gh(monkeypatch, out, code=1, stderr="gh: Not Found (HTTP 404)")
    assert guard.gh_read(ENV_PATH) == (404, {"message": "Not Found"})
    verdict = guard.decide(MAIN, REPO, guard.gh_read)
    assert verdict is not None and "does not exist" in verdict


def test_gh_read_a_200_with_no_body_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    _gh(monkeypatch, "HTTP/2.0 200 OK\r\nContent-Length: 0\r\n\r\n")
    assert guard.gh_read(ENV_PATH) == (200, None)
    _gh(monkeypatch, "HTTP/2.0 200 OK\r\nContent-Length: 0")  # no blank line at all
    assert guard.gh_read(ENV_PATH) == (200, None)
    assert guard.decide(MAIN, REPO, guard.gh_read) is not None  # no body: refused


@pytest.mark.parametrize(
    ("stdout", "code"),
    [("", 0), ('{"name": "release"}', 0), ("", 1), ("gh: could not connect", 4)],
    ids=["empty", "no-status-line", "non-zero-empty", "non-zero-text"],
)
def test_gh_read_with_no_status_line_raises_and_the_guard_refuses(
    monkeypatch: pytest.MonkeyPatch, stdout: str, code: int
) -> None:
    _gh(monkeypatch, stdout, code=code, stderr="error connecting to api.github.com")
    with pytest.raises(RuntimeError, match="no HTTP status"):
        guard.gh_read(ENV_PATH)
    verdict = guard.decide(MAIN, REPO, guard.gh_read)
    assert verdict is not None and f"could not read {ENV_PATH}" in verdict


@pytest.mark.parametrize(
    "policies",
    [
        _policies({"name": "main", "type": "branch"}, {"name": "dev", "type": "branch"}),
        _policies(),
        _policies({"name": "main", "type": "tag"}),
    ],
)
def test_policies_other_than_exactly_main_are_refused(policies: Any) -> None:
    verdict = guard.decide(MAIN, REPO, _reader(policies=policies))
    assert verdict is not None and "scripts/setup-release-app.sh" in verdict


@pytest.mark.parametrize(
    "bad",
    [(500, {}), (403, {"message": "forbidden"}), RuntimeError("boom")],
)
def test_any_other_status_or_a_failing_reader_is_refused_naming_the_read(bad: Any) -> None:
    for kwargs in ({"env": bad}, {"policies": bad}):
        verdict = guard.decide(MAIN, REPO, _reader(**kwargs))
        assert verdict is not None
        assert "read" in verdict


def test_the_one_good_shape_is_allowed() -> None:
    assert guard.decide(MAIN, REPO, _reader()) is None


def test_main_exits_zero_when_allowed_and_one_with_a_single_refusing_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(guard, "gh_read", _reader())
    assert guard.main(["--ref", MAIN, "--repo", REPO]) == 0
    assert capsys.readouterr().out.count("refusing:") == 0

    assert guard.main(["--ref", "refs/heads/feat/x", "--repo", REPO]) == 1
    out = capsys.readouterr()
    assert (out.out + out.err).count("refusing:") == 1
