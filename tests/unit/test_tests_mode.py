"""The declared `tests: ci` default (spec 2026-11-19-local-suite-cost R8, §3.F).

`.fr/ci.yaml` may declare `tests: ci` beside `gate_checks`, read at HEAD. When it
does, the `deliver` brief and each phase executor's brief carry
`tests: {mode: ci, fast_tier: ...}`; when it does not, they carry no `tests` key.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fr.run.ci_evidence import (
    CiEvidenceRefused,
    declared_fast_tier,
    declared_tests_mode,
    load_gate_checks,
)
from fr.workflow.model import Step

from tests.unit.test_run_cli import (
    _GROUPED_SHAPE,
    _brief_of,
    _invoke,
    _repo,
    _started_grouped_with_plan,
    _write_shape,
)

pytestmark = pytest.mark.own_artifacts

FAST_TIER = "uv run pytest --fr-scope origin/main -n 2 -q --no-cov"
FAST_TIER_DECL = 'fast_tier: "uv run pytest --fr-scope {base} -n 2 -q --no-cov"\n'


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _with_ci_yaml(tmp_path: Path, body: str | None) -> Path:
    """A repo with `origin/main` as its default ref and `.fr/ci.yaml` committed."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    origin, root = tmp_path / "origin.git", tmp_path / "work"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "-q", "-b", "main", str(root))
    (root / "seed").write_text("s\n")
    if body is not None:
        (root / ".fr").mkdir()
        (root / ".fr" / "ci.yaml").write_text(body)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "seed")
    _git(root, "remote", "add", "origin", str(origin))
    _git(root, "push", "-q", "origin", "main")
    _git(root, "remote", "set-head", "origin", "main")
    return root


def test_tests_ci_is_declared(tmp_path: Path) -> None:
    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n")
    assert declared_tests_mode(root) == "ci"


def test_no_key_and_no_file_declare_nothing(tmp_path: Path) -> None:
    assert declared_tests_mode(_with_ci_yaml(tmp_path / "a", "gate_checks: [ci-ok]\n")) is None
    assert declared_tests_mode(_with_ci_yaml(tmp_path / "b", None)) is None


@pytest.mark.parametrize("value", ["local", "true", "[ci]", "''"])
def test_any_other_value_is_refused(tmp_path: Path, value: str) -> None:
    root = _with_ci_yaml(tmp_path, f"gate_checks: [ci-ok]\ntests: {value}\n")
    with pytest.raises(CiEvidenceRefused, match="tests: ci"):
        declared_tests_mode(root)


@pytest.mark.parametrize(
    "body",
    ["tests: ci\n", "gate_checks: []\ntests: ci\n", "gate_checks: ci-ok\ntests: ci\n"],
)
def test_tests_ci_without_valid_gate_checks_is_refused(tmp_path: Path, body: str) -> None:
    """p3-r6: `deliver` would refuse `tests: ci` without gate checks, so the
    declaration refuses up front, saying why."""
    root = _with_ci_yaml(tmp_path, body)
    with pytest.raises(CiEvidenceRefused, match="gate_checks") as e:
        declared_tests_mode(root)
    assert "tests: ci" in str(e.value)


def test_a_declared_fast_tier_is_read_with_its_base(tmp_path: Path) -> None:
    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n" + FAST_TIER_DECL)
    assert declared_fast_tier(root) == "uv run pytest --fr-scope {base} -n 2 -q --no-cov"


def test_no_fast_tier_declares_none(tmp_path: Path) -> None:
    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n")
    assert declared_fast_tier(root) is None
    assert declared_fast_tier(_with_ci_yaml(tmp_path / "b", None)) is None


@pytest.mark.parametrize(
    "value",
    ["3", "[a, b]", "''", '"run {other}"', '"run {base} {0}"', '"run {"', '"run {base!r}"'],
)
def test_a_fast_tier_that_is_not_a_command_with_only_base_is_refused(
    tmp_path: Path, value: str
) -> None:
    root = _with_ci_yaml(tmp_path, f"gate_checks: [ci-ok]\ntests: ci\nfast_tier: {value}\n")
    with pytest.raises(CiEvidenceRefused, match="fast_tier"):
        declared_fast_tier(root)


CPUS_TIER = "fr hosts run --cpus 1-6 -- npx playwright test --since {base} --workers='{cpus}'"
UNFILLED = "fills in {cpus}. Fix: start the command that takes it as `fr hosts run --cpus MIN-MAX"


@pytest.mark.parametrize(
    "value",
    [
        CPUS_TIER,
        "uv run fr hosts run --cpus=2 -- ./sweep.sh {cpus}",
        "cd web && fr hosts run --wait 60 --cpus 2-6 -- sh -c 'node sweep.cjs {cpus}' | tee log",
        # the nearest `fr hosts run` fills it in
        "fr hosts run -- fr hosts run --cpus 1-4 -- ./sweep.sh {cpus}",
        # review p1-r2: a `$( )`, a quoted or escaped operator and a redirect start no command
        "fr hosts run --cpus 1-6 -- npx playwright test $(git diff --name-only {base}) "
        "--workers='{cpus}'",
        "fr hosts run --cpus 2 -- ./sweep.sh ';' \\; {cpus}",
        "fr hosts run --cpus 2 -- sh -c 'cd web; ./sweep.sh {cpus}'",
        "fr hosts run --cpus 2 -- ./sweep.sh 2>&1 {cpus}",
        # review p1-r9: a `$( )` in another one, and a quote in a quote
        'fr hosts run --cpus 1-6 -- ./sweep.sh $(cd "$(git rev-parse --show-toplevel)" && ls) '
        "{cpus}",
        """sh -c "cd web && fr hosts run --cpus 2 -- sh -c 'true; ./sweep.sh {cpus}'\"""",
        "fr hosts run --cpus 2 ./sweep.sh {cpus}",  # `--` may be left out
        # review p1-r11: a parenthesis in quotes groups nothing
        "fr hosts run --cpus 2 -- sh -c '(cd web && ./sweep.sh {cpus})'",
        "fr hosts run --cpus 2 -- node -e 'run({cpus})'",
        "fr hosts run --cpus 2 -- ./sweep.sh --grep '(' {cpus}",
        'fr hosts run --cpus 2 -- ./sweep.sh --grep "it\'s (" {cpus}',
        "fr hosts run --cpus 2 -- ./sweep.sh `git diff | head` {cpus}",  # l-simplicity-r2
        # review p1-r13: a line that goes on
        "fr hosts run \\\n  --cpus 2-6 -- ./sweep.sh {cpus}",
        "fr hosts run --cpus 2 -- diff <(ls a) <(ls b) {cpus}",
        # review p1-r3: an escaped `{{cpus}}` is no placeholder, as before
        "fr hosts run -- uv run pytest -n '{{cpus}}'",
        "./tool --format '{{cpus}}'",
    ],
)
def test_cpus_behind_fr_hosts_run_with_cpus_is_kept(tmp_path: Path, value: str) -> None:
    """Spec 2027-01-batch-custom-compute-budget R4."""
    root = _with_ci_yaml(
        tmp_path, f"gate_checks: [ci-ok]\ntests: ci\nfast_tier: {json.dumps(value)}\n"
    )
    assert declared_fast_tier(root) == value


@pytest.mark.parametrize(
    ("value", "fix"),
    [
        ("./sweep.sh {cpus}", UNFILLED),
        ("./sweep.sh --grep=a#b {cpus}", UNFILLED),  # review p1-r2: `#` in a word is no comment
        ("./sweep.sh {cpus} && fr hosts run --cpus 2 -- true", UNFILLED),
        ("fr hosts run -- ./sweep.sh {cpus}", UNFILLED),
        ("fr hosts run --cpus {cpus} -- ./sweep.sh", UNFILLED),
        # a later command of the same line: nothing fills it in
        ("fr hosts run --cpus 2 -- true; ./sweep.sh {cpus}", UNFILLED),
        ("(fr hosts run --cpus 2 -- true); ./sweep.sh {cpus}", UNFILLED),
        ("fr hosts run --cpus 2 -- true && ./sweep.sh {cpus}", UNFILLED),
        ("fr hosts run --cpus 2 -- true | ./sweep.sh {cpus}", UNFILLED),
        ("fr hosts run --cpus 2 -- true & ./sweep.sh {cpus}", UNFILLED),
        # review p1-r9: it stands in quotes or in a `$( )` of its own
        ("sh -c 'fr hosts run --cpus 2 -- true' && ./sweep.sh {cpus}", UNFILLED),
        ("sh -c 'fr hosts run --cpus 2 -- true' {cpus}", UNFILLED),
        ("echo $(fr hosts run --cpus 2 -- true) {cpus}", UNFILLED),
        ("fr hosts run --cpus 2 -- ./sweep.sh $(echo {cpus})", UNFILLED),
        ("fr hosts run --cpus 2 -- ./sweep.sh `echo {cpus}`", UNFILLED),  # l-simplicity-r2
        ("` fr hosts run --cpus 2 -- true ` {cpus}", UNFILLED),
        ("(fr hosts run --cpus 2 -- true) {cpus}", UNFILLED),
        # review p1-r12: a backslash in single quotes escapes nothing
        ("fr hosts run --cpus 2 -- tr '\\' / && ./sweep.sh {cpus}", UNFILLED),
        ("fr hosts run --cpus 2 -- true\n./sweep.sh {cpus}", UNFILLED),
        # review p1-r10: the ` -- ` of another command
        ("fr hosts run --cpus 2 ./build.sh && npm run sweep -- --workers={cpus}", UNFILLED),
        ("fr hosts run --cpus 2 -- fr hosts run -- ./sweep.sh {cpus}", UNFILLED),
        ("fr hosts run --cpus 2 -- ./sweep.sh {cpus!r}", "names 'cpus'. Fix: remove it"),
        ("fr hosts run --cpus 2 -- ./sweep.sh {cpus:>3}", "names 'cpus'. Fix: remove it"),
        ("fr hosts run --cpus 2 -- ./sweep.sh {workers}", "names 'workers'. Fix: remove it"),
    ],
)
def test_cpus_anywhere_else_and_any_other_placeholder_are_refused_naming_the_fix(
    tmp_path: Path, value: str, fix: str
) -> None:
    root = _with_ci_yaml(
        tmp_path, f"gate_checks: [ci-ok]\ntests: ci\nfast_tier: {json.dumps(value)}\n"
    )
    with pytest.raises(CiEvidenceRefused, match="fast_tier") as e:
        declared_fast_tier(root)
    assert fix in str(e.value)


def test_the_briefs_keep_cpus_and_fill_in_base(tmp_path: Path) -> None:
    from fr.run.brief import tests_brief

    root = _with_ci_yaml(tmp_path, f"gate_checks: [ci-ok]\ntests: ci\nfast_tier: {CPUS_TIER!r}\n")
    want = CPUS_TIER.replace("{base}", "origin/main")
    assert "'{cpus}'" in want
    assert tests_brief(root, _executor_step()) == {"tests": {"mode": "ci", "fast_tier": want}}
    assert tests_brief(root, _deliver_step()) == {"tests": {"mode": "ci", "fast_tier": want}}


def test_a_fast_tier_with_cpus_and_no_base_keeps_it(tmp_path: Path) -> None:
    from fr.run.brief import tests_brief

    value = "fr hosts run --cpus 1-6 -- ./sweep.sh {cpus}"
    root = _with_ci_yaml(tmp_path, f"gate_checks: [ci-ok]\ntests: ci\nfast_tier: {value!r}\n")
    assert tests_brief(root, _executor_step()) == {"tests": {"mode": "ci", "fast_tier": value}}


def test_an_escaped_cpus_reaches_the_brief_as_before(tmp_path: Path) -> None:
    """Review p1-r3: `{{cpus}}` is the text `{cpus}`, which `fr hosts run` fills in."""
    from fr.run.brief import tests_brief

    value = "fr hosts run -- uv run pytest -n '{{cpus}}' --since {base}"
    root = _with_ci_yaml(tmp_path, f"gate_checks: [ci-ok]\ntests: ci\nfast_tier: {value!r}\n")
    want = "fr hosts run -- uv run pytest -n '{cpus}' --since origin/main"
    assert tests_brief(root, _executor_step()) == {"tests": {"mode": "ci", "fast_tier": want}}


def test_a_fast_tier_without_tests_ci_is_refused(tmp_path: Path) -> None:
    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\n" + FAST_TIER_DECL)
    with pytest.raises(CiEvidenceRefused, match="tests: ci"):
        declared_fast_tier(root)


def test_the_key_is_read_at_head_not_in_the_working_tree(tmp_path: Path) -> None:
    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\n")
    (root / ".fr" / "ci.yaml").write_text("gate_checks: [ci-ok]\ntests: ci\n")
    assert declared_tests_mode(root) is None


def test_load_gate_checks_still_ignores_unknown_keys(tmp_path: Path) -> None:
    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\nother: 1\n")
    assert load_gate_checks(root) == ["ci-ok"]


def _deliver_step() -> Step:
    return Step.model_validate({"id": "deliver", "kind": "agent", "evidence": ["tests", "docs"]})


def _executor_step() -> Step:
    return Step.model_validate(
        {"id": "implement-phase", "kind": "agent", "agent": "super-fr:fr-phase-executor"}
    )


def _reviewer_step() -> Step:
    return Step.model_validate(
        {"id": "review-phase", "kind": "agent", "evidence": ["review", "reviewer"]}
    )


def test_the_briefs_carry_the_declared_mode_and_the_fast_tier(tmp_path: Path) -> None:
    from fr.run.brief import tests_brief

    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n" + FAST_TIER_DECL)
    want = {"tests": {"mode": "ci", "fast_tier": FAST_TIER}}
    assert tests_brief(root, _deliver_step()) == want
    assert tests_brief(root, _executor_step()) == want
    assert tests_brief(root, _reviewer_step()) == {}


def test_without_a_declared_fast_tier_the_briefs_carry_the_mode_alone(tmp_path: Path) -> None:
    """p3-r1: fr ships no fast tier; the command is the repo's, so a repo that
    names none gets `tests: {mode: ci}` and runs its touched tests its own way."""
    from fr.run.brief import tests_brief

    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n")
    assert tests_brief(root, _deliver_step()) == {"tests": {"mode": "ci"}}
    assert tests_brief(root, _executor_step()) == {"tests": {"mode": "ci"}}


def test_without_the_key_the_briefs_carry_no_tests_key(tmp_path: Path) -> None:
    from fr.run.brief import tests_brief

    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\n")
    assert tests_brief(root, _deliver_step()) == {}
    assert tests_brief(root, _executor_step()) == {}


def _member_brief(tmp_path: Path, ci_yaml: str | None) -> dict:
    repo = _repo(tmp_path)
    if ci_yaml is not None:
        (repo / ".fr").mkdir(exist_ok=True)
        (repo / ".fr" / "ci.yaml").write_text(ci_yaml)
        _git(repo, "add", ".fr/ci.yaml")
        _git(repo, "commit", "-q", "-m", "ci: declare tests evidence")
    # A remote with a HEAD, so the fast tier's `{base}` resolves (l-errors-r1: a
    # base git cannot name now refuses the brief rather than going blank).
    origin = tmp_path / "member-origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(repo, "remote", "add", "origin", str(origin))
    _git(repo, "push", "-q", "origin", "HEAD:refs/heads/main")
    _git(repo, "remote", "set-head", "origin", "main")
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "grouped", _GROUPED_SHAPE)
    _started_grouped_with_plan(repo, shipped)
    result = _invoke(repo, shipped, ["run", "advance", "r1"])
    assert result.exit_code == 0, result.output
    return _brief_of(result.output)


def test_the_phase_executor_brief_carries_the_key_when_declared(tmp_path: Path) -> None:
    brief = _member_brief(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n" + FAST_TIER_DECL)
    assert brief["step"] == "code"
    assert brief["tests"]["mode"] == "ci"
    assert brief["tests"]["fast_tier"] == FAST_TIER


def test_the_phase_executor_brief_has_no_key_when_undeclared(tmp_path: Path) -> None:
    assert "tests" not in _member_brief(tmp_path, None)


def test_this_repo_declares_its_own_fast_tier(tmp_path: Path, own_config_root: Path) -> None:
    """This repo's own `.fr/ci.yaml` (from `origin/fr-config` under quiet), read through
    a fixture repo of its own: the checkout itself is quiet, so a read there asks the forge
    whether `fr-config` is protected, which a credential-free CI job cannot answer."""
    ci_yaml = (own_config_root / ".fr" / "ci.yaml").read_text(encoding="utf-8")
    root = _with_ci_yaml(tmp_path, ci_yaml)
    assert declared_tests_mode(root) == "ci"
    tier = declared_fast_tier(root)
    assert tier is not None and "--fr-scope {base}" in tier
    # gh#1940: the tier a phase runs is bounded in CI time and in wall clock
    assert "--fr-scope-budget " in tier and "--fr-scope-deadline " in tier


# --- lens-review fixes (l-errors-r1, l-errors-r4) ------------------------------------


@pytest.mark.parametrize("break_it", ["two-remotes", "no-remote"])
def test_a_fast_tier_with_no_base_refuses_the_brief(tmp_path: Path, break_it: str) -> None:
    """l-errors-r1: a declared `fast_tier` whose `{base}` cannot be resolved refuses
    the brief, with git's reason and the fix, rather than emitting a blank base."""
    from fr.run.brief import tests_brief
    from fr.run.verdict import RunRefusal

    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n" + FAST_TIER_DECL)
    if break_it == "two-remotes":
        _git(root, "remote", "rename", "origin", "first")
        _git(root, "remote", "add", "upstream", str(tmp_path / "origin.git"))
    else:
        _git(root, "remote", "remove", "origin")
    with pytest.raises(RunRefusal) as exited:
        tests_brief(root, _executor_step())
    assert exited.value.exit_code == 2
    err = " ".join(" ".join(line.text for line in exited.value.lines).split())
    assert "fast_tier" in err and "{base}" in err
    assert "git remote set-head" in err and "checkout.defaultRemote" in err
    if break_it == "two-remotes":
        assert "remote" in err and "no remote default ref" not in err


def test_a_mode_without_a_fast_tier_needs_no_base(tmp_path: Path) -> None:
    from fr.run.brief import tests_brief

    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n")
    _git(root, "remote", "remove", "origin")
    assert tests_brief(root, _executor_step()) == {"tests": {"mode": "ci"}}


def test_an_empty_ci_yaml_declares_nothing(tmp_path: Path) -> None:
    assert declared_tests_mode(_with_ci_yaml(tmp_path, "")) is None


@pytest.mark.parametrize("body", ["- tests\n- ci\n", "tests\n", "3\n"])
def test_a_ci_yaml_that_is_not_a_mapping_is_refused(tmp_path: Path, body: str) -> None:
    root = _with_ci_yaml(tmp_path, body)
    with pytest.raises(CiEvidenceRefused, match="mapping"):
        declared_tests_mode(root)
    with pytest.raises(CiEvidenceRefused, match="mapping"):
        declared_fast_tier(root)


def test_an_unborn_head_is_refused_not_read_as_absent(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "main")
    with pytest.raises(CiEvidenceRefused, match="could not read"):
        declared_tests_mode(tmp_path)


def test_a_corrupt_ci_yaml_object_is_refused_not_read_as_absent(tmp_path: Path) -> None:
    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n")
    blob = _git(root, "rev-parse", "HEAD:.fr/ci.yaml").strip()
    (root / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
    with pytest.raises(CiEvidenceRefused, match="could not read"):
        declared_tests_mode(root)


# --- suite_policy: the one reader (spec 2026-12-batch-handback-test-policy R1, R6) -----------


def test_suite_policy_is_none_without_tests_ci(tmp_path: Path) -> None:
    from fr.run.ci_evidence import suite_policy

    assert suite_policy(_with_ci_yaml(tmp_path / "a", "gate_checks: [ci-ok]\n")) is None
    assert suite_policy(_with_ci_yaml(tmp_path / "b", None)) is None


def test_suite_policy_without_a_fast_tier_has_the_mode_alone(tmp_path: Path) -> None:
    from fr.run.ci_evidence import SuitePolicy, suite_policy

    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n")
    _git(root, "remote", "remove", "origin")  # no tier: no base is needed
    assert suite_policy(root) == SuitePolicy("ci", None)


def test_suite_policy_fills_the_base_and_joins_the_command_to_one_line(tmp_path: Path) -> None:
    from fr.run.ci_evidence import SuitePolicy, suite_policy

    tier = "fast_tier: |\n  uv run pytest --fr-scope {base}\n    -n 2  -q --no-cov\n"
    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n" + tier)
    assert suite_policy(root) == SuitePolicy("ci", FAST_TIER)


@pytest.mark.parametrize(
    "body", ["gate_checks: [ci-ok]\ntests: nope\n", "tests: ci\n", "- tests\n- ci\n"]
)
def test_suite_policy_refuses_a_policy_it_cannot_read(tmp_path: Path, body: str) -> None:
    from fr.run.ci_evidence import FastTierBaseError, suite_policy

    with pytest.raises(CiEvidenceRefused) as refused:
        suite_policy(_with_ci_yaml(tmp_path, body))
    assert not isinstance(refused.value, FastTierBaseError)


def test_a_fast_tier_that_names_no_base_owes_none(tmp_path: Path) -> None:
    """l-docs-accuracy-r3: a tier without `{base}` runs also where no default ref is named."""
    from fr.run.ci_evidence import SuitePolicy, suite_policy

    root = _with_ci_yaml(
        tmp_path, "gate_checks: [ci-ok]\ntests: ci\nfast_tier: make  fast ARGS='{{x}}'\n"
    )
    _git(root, "remote", "remove", "origin")
    assert suite_policy(root) == SuitePolicy("ci", "make fast ARGS='{x}'")


def test_a_git_timeout_naming_the_base_is_a_refusal_with_its_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r1: `remote_default_ref` raises when git does not answer (a loaded host's timeout)."""
    from fr.git import GitUnavailableError
    from fr.run.ci_evidence import FastTierBaseError, suite_policy

    def _hangs(root: Path) -> str:
        raise GitUnavailableError("git timed out after 30 s")

    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n" + FAST_TIER_DECL)
    monkeypatch.setattr("fr.run.ci_evidence.remote_default_ref", _hangs)
    with pytest.raises(FastTierBaseError) as refused:
        suite_policy(root)
    assert refused.value.reason == "git timed out after 30 s"


@pytest.mark.parametrize("break_it", ["two-remotes", "no-remote"])
def test_suite_policy_refuses_a_base_git_cannot_name(tmp_path: Path, break_it: str) -> None:
    """The cases of `test_a_fast_tier_with_no_base_refuses_the_brief`: never a blank base,
    and git's reason is kept for the brief that prints it."""
    from fr.run.ci_evidence import FastTierBaseError, suite_policy

    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\ntests: ci\n" + FAST_TIER_DECL)
    if break_it == "two-remotes":
        _git(root, "remote", "rename", "origin", "first")
        _git(root, "remote", "add", "upstream", str(tmp_path / "origin.git"))
    else:
        _git(root, "remote", "remove", "origin")
    with pytest.raises(FastTierBaseError) as refused:
        suite_policy(root)
    assert isinstance(refused.value, CiEvidenceRefused)
    assert refused.value.reason
    assert "{base}" in str(refused.value) and refused.value.reason in str(refused.value)
    if break_it == "two-remotes":
        assert "remote" in refused.value.reason
        assert refused.value.reason != "no remote default ref"
