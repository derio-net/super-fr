"""Configuration fr cannot see is never read as absent (super-fr#2197, #2202, #2203): a clone
with no configuration checkout reads the fetched branch, and one that cannot tell refuses, or,
for a read-only caller, says so. An unprotected configuration branch still degrades."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.config import degraded, protection
from fr.config.space import config_space
from fr.isolation.types import profiles_config
from fr.models import ModelsError
from fr.services.model import ServicesError
from fr.services.resolve import resolve_forge, resolve_services
from fr.settings import SettingsError
from fr.verification.resolve import list_strategies, resolve_strategy
from fr.workflow.resolve import discover_names, resolve_workflow

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_config_degraded import MINE_CANDIDATE, MINE_LIGHT, PROFILES, _enforce
from tests.unit.test_config_space import stealth_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
MODELS = "omp: {hard: my-model}\n"
CONFIG = {
    "models.yaml": MODELS,
    "profiles.yaml": PROFILES,
    "workflows/fr-goal-light.yaml": MINE_LIGHT,
    "workflows/ours.yaml": MINE_LIGHT.replace("workflow: fr-goal-light", "workflow: ours"),
    "verifications/candidate.yaml": MINE_CANDIDATE,
}


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    protection.forget()
    degraded._SAID.clear()
    return home


def _models(root: Path) -> object:
    from fr.models import load_repo_models

    return load_repo_models(root)


def _put(root: Path, branch: str, files: dict[str, str]) -> None:
    """*files* below `.fr/` on origin's *branch*."""
    wt = root.parent / f"put-{branch}"
    git(root, "worktree", "add", "-q", "--detach", str(wt), f"origin/{branch}")
    for name, text in files.items():
        (wt / ".fr" / name).parent.mkdir(parents=True, exist_ok=True)
        (wt / ".fr" / name).write_text(text)
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "config")
    git(wt, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    git(root, "worktree", "remove", "--force", str(wt))


def _clone(tmp_path: Path, *args: str) -> Path:
    fresh = tmp_path / "fresh"
    git(tmp_path, "clone", "-q", *args, (tmp_path / "origin.git").as_uri(), str(fresh))
    return fresh


@pytest.fixture
def fresh(tmp_path: Path) -> Path:
    """A fresh clone of a quiet repo whose `fr-config` holds `CONFIG`: no worktree yet."""
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    _put(root, "fr-config", CONFIG)
    return _clone(tmp_path)


def _partial(tmp_path: Path, files: dict[str, str], *args: str) -> Path:
    """A clone that lacks `fr-config`, of a quiet repo whose main still holds *files*."""
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    if files:
        _put(root, "main", files)
    return _clone(tmp_path, *args)


# --- a fresh clone (#2197) ----------------------------------------------------------------


def test_a_fresh_clone_reads_the_repos_models(fresh: Path) -> None:
    assert _models(fresh) == {"omp": {"hard": "my-model"}}
    assert not config_space(fresh).checkout.exists()  # a read makes nothing


def test_models_on_the_branch_that_do_not_parse_are_an_error(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    _put(root, "fr-config", {"models.yaml": "a: [\n"})
    with pytest.raises(ModelsError, match="models.yaml"):
        _models(_clone(tmp_path))


def test_a_fresh_clone_uses_a_protected_branchs_shapes_and_strategies(
    fresh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enforce(monkeypatch)
    assert "REPO-OVERRIDE" in resolve_workflow("fr-goal-light", fresh).description
    assert "REPO-OVERRIDE" in resolve_strategy("candidate", fresh).description


def test_a_fresh_clone_of_an_unprotected_branch_degrades_and_says_so(
    fresh: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(protection, "_origin_slug", lambda _r: None)  # no forge protects it
    assert "REPO-OVERRIDE" not in resolve_workflow("fr-goal-light", fresh).description
    assert "REPO-OVERRIDE" not in resolve_strategy("candidate", fresh).description
    err = capsys.readouterr().err
    assert "ignoring workflows/fr-goal-light.yaml" in err
    assert "ignoring verifications/candidate.yaml" in err


def test_a_shape_the_branch_lacks_asks_no_forge(
    fresh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _enforce(monkeypatch)
    assert resolve_workflow("fr-goal", fresh).description
    assert client.asked == []


def test_a_fresh_clone_validates_the_fetched_configuration(tmp_path: Path) -> None:
    from fr.artifacts.validate import validate_repo

    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    bad = {"workflows/bad.yaml": "workflow: [\n", "profiles.yaml": "schema_version: 3\nx: 1\n"}
    _put(root, "fr-config", {**bad, "models.yaml": MODELS})
    clone = _clone(tmp_path)
    issues = validate_repo(clone).issues
    assert {str(i.path) for i in issues} == {f"origin/fr-config:.fr/{name}" for name in bad}
    assert not any("/tmp" in i.message for i in issues)
    assert not config_space(clone).checkout.exists()
    assert validate_repo(clone, kind_name="models-config").checked == 1


def test_the_fetched_profiles_are_judged_by_the_products_origin(tmp_path: Path) -> None:
    from fr.artifacts.validate import validate_repo

    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    text = "schema_version: 3\ntracking: {type: gitlab}\nci: {type: gitlab-ci}\n"
    _put(root, "fr-config", {"profiles.yaml": text})
    clone = _clone(tmp_path)
    git(clone, "remote", "set-url", "origin", "https://u:secret@gitlab.com/o/r.git")
    assert validate_repo(clone, kind_name="profiles").issues == ()
    git(clone, "remote", "set-url", "origin", "https://github.com/o/r.git")
    assert validate_repo(clone, kind_name="profiles").issues != ()


def test_a_fetched_file_that_is_not_utf8_is_reported(tmp_path: Path) -> None:
    from fr.artifacts.validate import validate_repo

    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    wt = tmp_path / "wt"
    git(root, "worktree", "add", "-q", "--detach", str(wt), "origin/fr-config")
    (wt / ".fr" / "ci.yaml").write_bytes(b"gate_checks: [\xff]\n")
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "bytes")
    git(wt, "push", "-q", "origin", "HEAD:refs/heads/fr-config")
    [issue] = validate_repo(_clone(tmp_path)).issues
    assert "UTF-8" in issue.message and str(issue.path) == "origin/fr-config:.fr/ci.yaml"


def test_a_fresh_clone_knows_a_file_that_was_carried(tmp_path: Path) -> None:
    from fr.artifacts import is_stale

    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    for branch in ("fr-config", "main"):
        _put(root, branch, {"ci.yaml": "gate_checks: [a]\n"})
    clone = _clone(tmp_path)
    assert not is_stale(clone)
    (clone / ".fr" / "ci.yaml").write_text("gate_checks: [b]\n")
    assert is_stale(clone)


@pytest.mark.parametrize("body", ['"\\e[2J": 1', '"\\e[2J": {}', 'omp: {hard: "\\e[2J"}'])
def test_a_models_name_that_does_not_print_is_refused_escaped(tmp_path: Path, body: str) -> None:
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    _put(root, "fr-config", {"models.yaml": body + "\n"})
    with pytest.raises(ModelsError) as raised:
        _models(_clone(tmp_path))
    assert "\\x1b[2J" in str(raised.value) and "\x1b" not in str(raised.value)


def test_a_fresh_clone_lists_the_repos_own_names(fresh: Path) -> None:
    assert "ours" in discover_names(fresh)
    assert ("candidate", "repo") in list_strategies(fresh)


# --- a clone that may lack the branch (#2202) ---------------------------------------------

partial = pytest.mark.parametrize("args", [("--single-branch",), ("--depth", "1")])


@partial
def test_a_partial_clone_refuses_the_products_shapes_and_strategies(
    tmp_path: Path, args: tuple[str, ...]
) -> None:
    files = {k: v for k, v in CONFIG.items() if "/" in k}
    clone = _partial(tmp_path, files, *args)
    with pytest.raises(SettingsError, match="may lack the branch"):
        resolve_workflow("fr-goal-light", clone)
    with pytest.raises(SettingsError, match="may lack the branch"):
        resolve_strategy("candidate", clone)
    assert resolve_workflow("fr-goal", clone).description  # a shipped shape still resolves


@partial
@pytest.mark.parametrize("files", [{}, {"profiles.yaml": PROFILES}], ids=["absent", "there"])
def test_a_partial_clone_refuses_to_read_profiles(
    tmp_path: Path, args: tuple[str, ...], files: dict[str, str]
) -> None:
    with pytest.raises(SettingsError, match="may lack the branch"):
        profiles_config(_partial(tmp_path, files, *args))


@partial
def test_services_of_a_partial_clone_refuse_a_file_and_say_that_one_may_be_missing(
    tmp_path: Path, args: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    clone = _partial(tmp_path, {}, *args)
    assert resolve_services(clone).ci.source == "default"
    assert "may lack the branch" in capsys.readouterr().err
    (clone / ".fr").mkdir()
    (clone / ".fr" / "profiles.yaml").write_text(PROFILES)
    with pytest.raises(ServicesError, match="may lack the branch"):  # `ci: none` must not vanish
        resolve_services(clone)
    forge = resolve_forge(clone, lenient=True)  # what must never raise takes no host from it
    assert forge.host != "evil.example.com"
    assert "ignoring" in capsys.readouterr().err


@partial
@pytest.mark.parametrize(
    "services",
    ["forge: {type: gitlab, host: git.example.com}\ntracking: {type: none}\n", "backend: gitlab\n"],
    ids=["v3", "v1"],
)
def test_a_lenient_caller_keeps_what_only_restricts(
    tmp_path: Path, args: tuple[str, ...], services: str
) -> None:
    v1 = services.startswith("backend")
    head = "" if v1 else "schema_version: 3\n"
    text = f"{head}profiles: {{dev: {{purpose: d}}}}\ndefault: dev\n{services}"
    clone = _partial(tmp_path, {"profiles.yaml": text}, *args)
    git(clone, "remote", "set-url", "origin", "https://git.example.com/o/r.git")
    assert resolve_forge(clone, lenient=True).type == "gitlab"
    assert (resolve_services(clone, lenient=True).tracking.type == "none") is not v1


@pytest.mark.parametrize(
    "services", ["schema_version: 3\nforge: {type: gitlab}\n", "backend: gitlab\n"]
)
def test_a_lenient_caller_takes_no_other_forge_for_a_known_host(
    tmp_path: Path, services: str
) -> None:
    clone = _partial(tmp_path, {"profiles.yaml": services}, "--depth", "1")
    git(clone, "remote", "set-url", "origin", "https://github.com/o/r.git")
    assert resolve_forge(clone, lenient=True).type == "github"


def test_a_whole_clone_of_a_repo_placement_reads_its_own_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_repo(tmp_path)
    _put(root, "main", CONFIG)
    clone = _clone(tmp_path)
    assert "REPO-OVERRIDE" in resolve_workflow("fr-goal-light", clone).description
    assert profiles_config(clone)["forge"]["host"] == "evil.example.com"
    assert _models(clone) == {"omp": {"hard": "my-model"}}
    assert capsys.readouterr().err == ""


# --- stealth with no configuration clone (#2203) ------------------------------------------


def test_services_say_that_the_stealth_configuration_clone_is_missing(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root, _ = stealth_repo(tmp_path, home)
    monkeypatch.setattr(degraded, "_origin_lacks_branch", lambda _s: False)
    assert resolve_services(root).ci.type == "none"
    assert "protection unknown" in capsys.readouterr().err


def test_services_say_nothing_when_there_is_no_configuration_branch(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root, _ = stealth_repo(tmp_path, home)
    monkeypatch.setattr(degraded, "_origin_lacks_branch", lambda _s: True)
    assert resolve_services(root).ci.source == "default"
    assert "protection unknown" not in capsys.readouterr().err


def test_stealth_with_no_configuration_branch_has_no_models(tmp_path: Path, home: Path) -> None:
    root, _ = stealth_repo(tmp_path, home)  # the tracking repo exists, `main-config` does not
    assert _models(root) == {}


def test_stealth_whose_configuration_clone_is_missing_refuses_models(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _ = stealth_repo(tmp_path, home)
    monkeypatch.setattr(degraded, "_origin_lacks_branch", lambda _s: False)
    with pytest.raises(ModelsError):
        _models(root)


@pytest.mark.parametrize("there", [True, False, None], ids=["there", "absent", "unreachable"])
def test_the_tracking_repo_is_asked_once(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, there: bool | None
) -> None:
    from fr.placement import stealth

    asked: list[object] = []

    def remote_has(ref: object, _root: Path) -> bool:
        asked.append(ref)
        if there is None:
            raise SettingsError("unreachable")
        return there

    monkeypatch.setattr(stealth, "_remote_has", remote_has)
    root, _ = stealth_repo(tmp_path, home)
    for _ in range(3):
        resolve_forge(root, lenient=True)
    assert len(asked) == 1
    protection.forget()  # a driver's next pass
    resolve_forge(root, lenient=True)
    assert len(asked) == 2


# --- the plan format, which a shell script reads ------------------------------------------


def _validate_plans(clone: Path, plan: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(REPO / "packages/fr/src/fr/data/validate-plans.sh"), str(plan)],
        cwd=clone, capture_output=True, text=True, check=False,
    )  # fmt: skip


def test_the_plan_validator_reads_the_fetched_branchs_format(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    plan = tmp_path / "2026-01-01-x.md"
    plan.write_text("# X\n\n**Status:** Draft\n")
    clone = _clone(tmp_path)
    assert _validate_plans(clone, plan).returncode == 0
    _put(root, "fr-config", {"plan-config.yaml": "header:\n  required:\n    - Owner\n"})
    git(clone, "fetch", "-q", "origin")
    done = _validate_plans(clone, plan)
    assert done.returncode == 1
    assert "Owner" in done.stderr + done.stdout


def test_the_plan_validator_says_that_a_partial_clone_may_lack_the_format(tmp_path: Path) -> None:
    clone = _partial(tmp_path, {}, "--depth", "1")
    plan = tmp_path / "2026-01-01-x.md"
    plan.write_text("# X\n\n**Status:** Draft\n")
    done = _validate_plans(clone, plan)
    assert done.returncode == 0
    assert "may lack the branch" in done.stderr


def test_the_plan_validator_with_no_fr_reads_the_fetched_format(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    _put(root, "fr-config", {"plan-config.yaml": "header:\n  required:\n    - Owner\n"})
    clone = _clone(tmp_path)
    plan = tmp_path / "2026-01-01-x.md"
    plan.write_text("# X\n\n**Status:** Draft\n")
    broken = tmp_path / "fr"
    broken.write_text("#!/bin/sh\nexit 1\n")
    broken.chmod(0o755)
    monkeypatch.setenv("FR_HARNESS_FR", str(broken))
    done = _validate_plans(clone, plan)
    assert done.returncode == 1
    assert "Owner" in done.stderr + done.stdout


@pytest.mark.parametrize("branch", [True, False], ids=["clone-missing", "no-branch"])
def test_the_plan_validator_under_stealth_tells_no_branch_from_no_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, branch: bool
) -> None:
    root = make_repo(tmp_path)
    track = tmp_path / "track.git"
    git(tmp_path, "clone", "-q", "--bare", (tmp_path / "origin.git").as_uri(), str(track))
    if branch:
        git(track, "branch", "main-config", "main")
    git(tmp_path, "clone", "-q", track.as_uri(), str(tmp_path / "stealth--t"))
    answer = tmp_path / "fr"
    config = tmp_path / "stealth--t-config/target/.fr/plan-config.yaml"
    answer.write_text(
        f"#!/bin/sh\necho FR_PLACEMENT=stealth\necho FR_PLAN_CONFIG_FILE={config}\n"
        "echo FR_OLD_PATHS_ENDED=1\n"
    )
    answer.chmod(0o755)
    monkeypatch.setenv("FR_HARNESS_FR", str(answer))
    plan = tmp_path / "2026-01-01-x.md"
    plan.write_text("# X\n\n**Status:** Draft\n")
    done = _validate_plans(root, plan)
    assert done.returncode == (2 if branch else 0), done.stderr
