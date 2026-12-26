"""Where the driver reads `ci none` from (super-fr#2250, #2254): the declaration from the
repo's configuration space, the CI files from the product's default branch, and a declaration
it cannot read is an error, never "not `ci none`"."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.config import protection
from fr.triage.ci_none import ci_none_at
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_config_degraded import _enforce
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

NONE = "schema_version: 3\nprofiles: {}\nforge: {type: github}\nci: {type: none}\n"
WORKFLOW = {".github/workflows/ci.yml": "on: push\n"}


def _put(root: Path, branch: str, files: dict[str, str]) -> None:
    wt = root.parent / f"put-{branch}"
    git(root, "worktree", "add", "-q", "--detach", str(wt), f"origin/{branch}")
    for name, text in files.items():
        (wt / name).parent.mkdir(parents=True, exist_ok=True)
        (wt / name).write_text(text)
    git(wt, "add", "-A", "-f")
    git(wt, "commit", "-qm", "files")
    git(wt, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    git(root, "worktree", "remove", "--force", str(wt))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    protection.forget()
    return make_repo(tmp_path)


def test_a_quiet_repos_declaration_is_read_from_fr_config(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    push_quiet_switch(root, QUIET)
    _put(root, "main", WORKFLOW)
    _enforce(monkeypatch)
    assert ci_none_at(Checkout(root)) is False
    _put(root, "fr-config", {".fr/profiles.yaml": NONE})
    assert ci_none_at(Checkout(root)) is True


def test_a_quiet_repo_ignores_the_products_own_declaration(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    push_quiet_switch(root, QUIET)
    _put(root, "main", {**WORKFLOW, ".fr/profiles.yaml": NONE})
    _enforce(monkeypatch)
    assert ci_none_at(Checkout(root)) is False


def test_ci_files_are_still_looked_for_on_the_default_branch(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    push_quiet_switch(root, QUIET)
    _enforce(monkeypatch)
    assert ci_none_at(Checkout(root)) is True  # no CI file, nothing declared
    _put(root, "main", WORKFLOW)
    assert ci_none_at(Checkout(root)) is False


def test_an_unprotected_configuration_branch_never_lifts_the_checks(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    push_quiet_switch(root, QUIET)
    _put(root, "main", WORKFLOW)
    _put(root, "fr-config", {".fr/profiles.yaml": NONE})
    no_rule = protection.NotEnforced("o/r", "fr-config", "no rule")
    monkeypatch.setattr(protection, "protection_of", lambda *a, **k: no_rule)
    monkeypatch.setattr(protection, "fetch_tip", lambda *a, **k: None)
    assert ci_none_at(Checkout(root)) is False


@pytest.mark.parametrize("enforced", [True, False])
@pytest.mark.parametrize("stamp", ["schema_version: 1\n", ""])
def test_a_version_one_file_never_lifts_the_checks(
    root: Path, monkeypatch: pytest.MonkeyPatch, stamp: str, enforced: bool
) -> None:
    """Review d-r2: such a file declares no `ci`, and its detection discounts fr's own
    workflow, which is a CI file of the default branch like any other here."""
    push_quiet_switch(root, QUIET)
    _put(root, "main", {".github/workflows/acceptance-report.yml": "on: push\n"})
    _put(root, "fr-config", {".fr/profiles.yaml": f"{stamp}profiles: {{dev: {{purpose: x}}}}\n"})
    if enforced:
        _enforce(monkeypatch)
    else:
        no_rule = protection.NotEnforced("o/r", "fr-config", "no rule")
        monkeypatch.setattr(protection, "protection_of", lambda *a, **k: no_rule)
        monkeypatch.setattr(protection, "fetch_tip", lambda *a, **k: None)
    assert ci_none_at(Checkout(root)) is False


@pytest.mark.parametrize("enforced", [True, False])
@pytest.mark.parametrize(
    "declared",
    [
        "schema_version: 1\nbackend: gitlab\nhost: git.example.com\nprofiles: {}\n",
        "schema_version: 3\nprofiles: {}\nforge: {type: gitlab, host: git.example.com}\n",
        "",
    ],
)
def test_a_ci_file_of_a_forge_fr_can_only_guess_is_ci(
    root: Path, monkeypatch: pytest.MonkeyPatch, declared: str, enforced: bool
) -> None:
    """Review d-r5: an unknown host reads as github, whose CI files are not there."""
    push_quiet_switch(root, QUIET)
    _put(root, "main", {".gitlab-ci.yml": "test: {script: x}\n"})
    if declared:
        _put(root, "fr-config", {".fr/profiles.yaml": declared})
    if enforced:
        _enforce(monkeypatch)
    else:
        no_rule = protection.NotEnforced("o/r", "fr-config", "no rule")
        monkeypatch.setattr(protection, "protection_of", lambda *a, **k: no_rule)
    monkeypatch.setattr(protection, "fetch_tip", lambda *a, **k: None)
    git(root, "remote", "set-url", "origin", "git@git.example.com:o/r.git")
    assert ci_none_at(Checkout(root)) is False


@pytest.mark.parametrize("stamp", ["schema_version: 1\n", ""])
def test_a_version_one_file_under_repo_declares_no_ci(root: Path, stamp: str) -> None:
    """Review d-r8: its forge is a guess too, so another forge's CI file is still CI."""
    _put(
        root,
        "main",
        {
            ".gitlab-ci.yml": "test: {script: x}\n",
            ".fr/profiles.yaml": stamp + "profiles: {}\n",
        },
    )
    git(root, "remote", "set-url", "origin", "git@git.example.com:o/r.git")
    assert ci_none_at(Checkout(root)) is False


def test_another_forges_file_on_a_known_host_is_no_ci(root: Path) -> None:
    _put(root, "main", {".gitlab-ci.yml": "test: {script: x}\n"})
    git(root, "remote", "set-url", "origin", "git@github.com:o/r.git")
    assert ci_none_at(Checkout(root)) is True


def test_an_unread_protection_is_an_error(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    push_quiet_switch(root, QUIET)
    _put(root, "main", WORKFLOW)
    _put(root, "fr-config", {".fr/profiles.yaml": NONE})

    def unread(*_a: object, **_k: object) -> None:
        raise protection.ProtectionReadError("the forge timed out")

    monkeypatch.setattr(protection, "protection_of", unread)
    monkeypatch.setattr(protection, "fetch_tip", lambda *a, **k: None)
    with pytest.raises(TriageError, match="timed out"):
        ci_none_at(Checkout(root))


@pytest.mark.parametrize("placement", ["repo", "quiet"])
def test_a_declaration_that_does_not_parse_is_an_error(
    root: Path, monkeypatch: pytest.MonkeyPatch, placement: str
) -> None:
    _put(root, "main", WORKFLOW)
    if placement == "quiet":
        push_quiet_switch(root, QUIET)
        _enforce(monkeypatch)
    _put(root, "fr-config" if placement == "quiet" else "main", {".fr/profiles.yaml": "ci: [\n"})
    with pytest.raises(TriageError, match=r"profiles\.yaml"):
        ci_none_at(Checkout(root))


def test_an_unknown_ci_type_is_an_error_naming_it(root: Path) -> None:
    _put(root, "main", {**WORKFLOW, ".fr/profiles.yaml": NONE.replace("none", "nome")})
    with pytest.raises(TriageError, match="ci"):
        ci_none_at(Checkout(root))


def test_settings_git_did_not_give_are_an_error(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The placement decides where the declaration is, so an unread one is unread too."""
    push_quiet_switch(root, QUIET)
    _put(root, "main", WORKFLOW)
    real = subprocess.run

    def run(argv: list[str], *args: object, **kwargs: object) -> object:
        if "remote.origin.url" in argv:
            raise subprocess.TimeoutExpired(argv, 30)
        return real(argv, *args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr("fr.git.subprocess.run", run)
    with pytest.raises(TriageError, match="did not finish"):
        ci_none_at(Checkout(root))
