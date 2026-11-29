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
    assert "unprotected" in verdict


@pytest.mark.parametrize(
    "policy",
    [None, {"protected_branches": True, "custom_branch_policies": False}],
)
def test_an_environment_not_limited_to_custom_branches_is_refused(policy: Any) -> None:
    env = {**GOOD_ENV, "deployment_branch_policy": policy}
    verdict = guard.decide(MAIN, REPO, _reader(env=(200, env)))
    assert verdict is not None and "scripts/setup-release-app.sh" in verdict


def test_an_environment_admins_can_bypass_is_refused() -> None:
    env = {**GOOD_ENV, "can_admins_bypass": True}
    verdict = guard.decide(MAIN, REPO, _reader(env=(200, env)))
    assert verdict is not None and "bypass" in verdict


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
