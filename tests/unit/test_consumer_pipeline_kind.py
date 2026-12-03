"""The `consumer-pipeline` artifact kind (spec 2026-12-02-consumer-ci-pin R2, R3, R9).

A consumer repo's acceptance pipeline, scaffolded by `fr acceptance init`, is an
artifact whose version is read from its content: version 2 pins the fr install to a
release commit and checks out full history, anything else is version 1.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.acceptance.ci import SCAFFOLD_PATHS
from fr.acceptance.pin import FrPin
from fr.artifacts.registry import artifact_kind, iter_artifact_paths

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_kind_is_registered() -> None:
    kind = artifact_kind("consumer-pipeline")
    assert kind.current_version == 2
    assert set(kind.all_locators) == set(SCAFFOLD_PATHS.values())
    assert len(kind.all_locators) == 3


def test_this_repo_owns_no_consumer_pipeline() -> None:
    # super-fr's own acceptance pipeline installs `./packages/fr` (R9): its CI keeps
    # installing the code under test, so no file here is of the kind.
    assert list(iter_artifact_paths(REPO_ROOT, "consumer-pipeline")) == []


# --- ownership and the content stamp (R2, R3) --------------------------------

SHA = "0" * 40
MAIN = 'uv tool install "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"'
PINNED = FrPin(sha=SHA, tag="v9.0.0").install_line()

GITHUB = """\
name: acceptance-report

on:
  pull_request: {{}}

jobs:
  matrix:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0 # check judges merged rows against the default branch's history
          persist-credentials: false
      - uses: astral-sh/setup-uv@v5
      - name: Install fr
        run: {install}
      - name: Check matrix
        run: fr acceptance check
  debt:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - name: Install fr
        run: {install}
"""

GITLAB = """\
stages:
  - acceptance
{top}
acceptance-report:
  stage: acceptance
  image: python:3.14
{variables}  rules:
    - if: $CI_PIPELINE_SOURCE == "push"
  before_script:
    - curl -LsSf https://astral.sh/uv/install.sh | sh
    - {install}
  script:
    - fr acceptance check
"""


def _write(root: Path, ci_type: str, text: str) -> Path:
    path = root / SCAFFOLD_PATHS[ci_type]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _kind():
    return artifact_kind("consumer-pipeline")


def _owned(path: Path) -> bool:
    owns = _kind().owns
    assert owns is not None
    return owns(path)


@pytest.mark.parametrize("ci_type", ["github-actions", "gitea-actions"])
def test_an_actions_file_installing_main_is_owned_at_version_1(tmp_path, ci_type) -> None:
    path = _write(tmp_path, ci_type, GITHUB.format(install=MAIN))
    assert _owned(path)
    assert _kind().read_version(path) == 1
    assert list(iter_artifact_paths(tmp_path, "consumer-pipeline")) == [path]


@pytest.mark.parametrize("ci_type", ["github-actions", "gitea-actions"])
def test_a_pinned_full_history_actions_file_is_version_2(tmp_path, ci_type) -> None:
    path = _write(tmp_path, ci_type, GITHUB.format(install=PINNED))
    assert _owned(path)
    assert _kind().read_version(path) == 2


@pytest.mark.parametrize(
    "edit",
    [
        lambda t: t.replace("          fetch-depth: 0\n", "", 1),
        lambda t: t.replace(
            "          fetch-depth: 0 # check judges merged rows against the default "
            "branch's history\n",
            "",
        ),
        lambda t: t.replace("          fetch-depth: 0\n", "          fetch-depth: 1\n"),
    ],
    ids=["second-step-no-depth", "first-step-no-depth", "depth-1"],
)
def test_a_pinned_but_shallow_actions_file_is_version_1(tmp_path, edit) -> None:
    path = _write(tmp_path, "github-actions", edit(GITHUB.format(install=PINNED)))
    assert _kind().read_version(path) == 1


@pytest.mark.parametrize(
    "text",
    [
        GITHUB.format(install=MAIN).replace("name: acceptance-report\n", "name: ci\n"),
        GITHUB.format(install="uv tool install ruff"),
        GITHUB.format(install="uv tool install ./packages/fr"),
    ],
    ids=["no-header", "no-super-fr-line", "local-install"],
)
def test_a_file_without_header_or_super_fr_line_is_not_owned(tmp_path, text) -> None:
    path = _write(tmp_path, "github-actions", text)
    assert not _owned(path)
    assert list(iter_artifact_paths(tmp_path, "consumer-pipeline")) == []


def test_a_dot_git_url_counts_as_a_super_fr_line(tmp_path) -> None:
    install = MAIN.replace("super-fr@main", "super-fr.git@main")
    path = _write(tmp_path, "github-actions", GITHUB.format(install=install))
    assert _owned(path)
    assert _kind().read_version(path) == 1


JOB_DEPTH = '  variables:\n    GIT_DEPTH: "0" # check judges\n'


@pytest.mark.parametrize(
    ("top", "variables", "install", "version"),
    [
        ("", JOB_DEPTH, PINNED, 2),
        ('\nvariables:\n  GIT_DEPTH: "0"\n', "", PINNED, 2),
        ("", "", PINNED, 1),
        ("", JOB_DEPTH.replace('"0"', '"1"'), PINNED, 1),
        ("", "  variables:\n    GIT_DEPTH: 0\n", PINNED, 2),
        ("", JOB_DEPTH, MAIN, 1),
    ],
    ids=["job-depth", "top-depth", "absent", "depth-1", "unquoted", "unpinned"],
)
def test_gitlab_versions(tmp_path, top, variables, install, version) -> None:
    path = _write(
        tmp_path, "gitlab-ci", GITLAB.format(top=top, variables=variables, install=install)
    )
    assert _owned(path)
    assert _kind().read_version(path) == version


def test_a_gitlab_file_without_the_job_is_not_owned(tmp_path) -> None:
    text = GITLAB.format(top="", variables="", install=MAIN).replace("acceptance-report:", "build:")
    path = _write(tmp_path, "gitlab-ci", text)
    assert not _owned(path)


def test_writing_the_stamp_only_verifies_it(tmp_path) -> None:
    from fr.artifacts.registry import ArtifactStampError

    path = _write(tmp_path, "github-actions", GITHUB.format(install=PINNED))
    before = path.read_bytes()
    _kind().write_version(path, 2)
    assert path.read_bytes() == before
    with pytest.raises(ArtifactStampError, match="reads as consumer-pipeline 2, not 1"):
        _kind().write_version(path, 1)
    stale = _write(tmp_path, "gitea-actions", GITHUB.format(install=MAIN))
    with pytest.raises(ArtifactStampError, match="reads as consumer-pipeline 1, not 2"):
        _kind().write_version(stale, 2)


def test_validate_passes_a_version_2_file(tmp_path) -> None:
    path = _write(tmp_path, "github-actions", GITHUB.format(install=PINNED))
    assert _kind().validate(path) == []


def test_validate_names_an_unpinned_line(tmp_path) -> None:
    text = GITHUB.format(install=PINNED).replace(PINNED, MAIN, 1)
    path = _write(tmp_path, "github-actions", text)
    (problem,) = _kind().validate(path)
    assert "line 16" in problem and "not pinned" in problem
