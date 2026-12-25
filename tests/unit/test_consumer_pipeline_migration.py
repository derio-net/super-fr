"""The `consumer-pipeline` 1 -> 2 migration (spec 2026-12-02-consumer-ci-pin R4, R7).

The fixtures are the scaffolds fr wrote before the pin, copied from git history
(`tests/fixtures/consumer-pipeline/README.md`). `fr.acceptance.pin.default_ls_remote` is
stubbed by `tests/conftest.py` to answer every tag with one commit.
"""

from __future__ import annotations

from pathlib import Path

import fr
import pytest
from fr.acceptance import pin
from fr.acceptance.ci import SCAFFOLD_PATHS
from fr.acceptance.pin import FrPin, FrPinError, resolve_fr_pin
from fr.artifacts.registry import artifact_kind
from fr.artifacts.runner import run_migrations

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "consumer-pipeline"

ERAS = {
    "github-shallow": ("github-actions", "github-2026-shallow.yml"),
    "gitea-shallow": ("gitea-actions", "gitea-2026-shallow.yml"),
    "gitlab-shallow": ("gitlab-ci", "gitlab-2026-shallow.yml"),
    "github-main": ("github-actions", "github-2026-main.yml"),
}

COMMENT = " # check judges merged rows against the default branch's history"
MAIN_SPAN = (
    'uv tool install "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"'
)


def _pin() -> FrPin:
    return resolve_fr_pin(fr.__version__, ls_remote=pin.default_ls_remote)


def _seed(root: Path, ci_type: str, text: str) -> Path:
    path = root / SCAFFOLD_PATHS[ci_type]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _migrate(root: Path):
    return run_migrations(root, dry_run=False)


def _kind():
    return artifact_kind("consumer-pipeline")


@pytest.mark.parametrize("era", sorted(ERAS))
def test_every_era_ends_at_version_2(tmp_path: Path, era: str) -> None:
    ci_type, name = ERAS[era]
    path = _seed(tmp_path, ci_type, (FIXTURES / name).read_text())
    assert _kind().read_version(path) == 1

    report = _migrate(tmp_path)

    assert report.ok, report.failed
    assert [a.path for a in report.applied] == [path]
    assert _kind().read_version(path) == 2
    assert _kind().validate(path) == []


@pytest.mark.parametrize("era", sorted(ERAS))
def test_the_install_line_keeps_its_prefix(tmp_path: Path, era: str) -> None:
    ci_type, name = ERAS[era]
    before = (FIXTURES / name).read_text()
    path = _seed(tmp_path, ci_type, before)
    _migrate(tmp_path)
    want = [line.replace(MAIN_SPAN, _pin().install_line()) for line in before.splitlines()]
    after = path.read_text().splitlines()
    for line in want:
        if _pin().install_line() in line:
            assert line in after
    assert MAIN_SPAN not in path.read_text()


def _changes(before: list[str], after: list[str]) -> list[tuple[str, list[str], list[str]]]:
    """Every hunk between `before` and `after`, as `(op, old lines, new lines)`."""
    from difflib import SequenceMatcher

    return [
        (op, before[i1:i2], after[j1:j2])
        for op, i1, i2, j1, j2 in SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
        if op != "equal"
    ]


_INSERTED = ("with:", "variables:", "fetch-depth: 0", 'GIT_DEPTH: "0"')


@pytest.mark.parametrize("era", sorted(ERAS))
def test_only_the_named_lines_change(tmp_path: Path, era: str) -> None:
    ci_type, name = ERAS[era]
    before = (FIXTURES / name).read_text()
    path = _seed(tmp_path, ci_type, before)
    _migrate(tmp_path)
    after = path.read_text()
    assert after.endswith("\n")
    for op, old, new in _changes(before.splitlines(), after.splitlines()):
        if op == "insert":
            assert all(line.strip().startswith(_INSERTED) for line in new), new
        else:
            assert op == "replace", (op, old, new)
            assert [line.replace(MAIN_SPAN, _pin().install_line()) for line in old] == new


def test_a_github_step_with_no_with_gets_the_scaffolds_block(tmp_path: Path) -> None:
    path = _seed(tmp_path, "github-actions", (FIXTURES / "github-2026-shallow.yml").read_text())
    before = path.read_text()
    _migrate(tmp_path)
    # The first-era GitHub step has `with: persist-credentials: false` already; Gitea's has no
    # `with:` at all.
    assert (
        "      - uses: actions/checkout@v7\n        with:\n"
        f"          fetch-depth: 0{COMMENT}\n          persist-credentials: false\n"
    ) in path.read_text()
    assert before.count("\n") + 1 == path.read_text().count("\n")


def test_a_gitea_step_with_no_with_gets_with_and_depth(tmp_path: Path) -> None:
    path = _seed(tmp_path, "gitea-actions", (FIXTURES / "gitea-2026-shallow.yml").read_text())
    _migrate(tmp_path)
    assert (
        f"      - uses: actions/checkout@v4\n        with:\n          fetch-depth: 0{COMMENT}\n"
        "      - uses: astral-sh/setup-uv@v5\n"
    ) in path.read_text()


def test_fetch_depth_1_becomes_0(tmp_path: Path) -> None:
    text = (
        (FIXTURES / "github-2026-main.yml")
        .read_text()
        .replace(f"fetch-depth: 0{COMMENT}", f"fetch-depth: 1{COMMENT}")
    )
    path = _seed(tmp_path, "github-actions", text)
    _migrate(tmp_path)
    assert f"          fetch-depth: 0{COMMENT}\n" in path.read_text()
    assert _kind().read_version(path) == 2


def test_gitlab_gets_job_variables_after_stage_and_image(tmp_path: Path) -> None:
    path = _seed(tmp_path, "gitlab-ci", (FIXTURES / "gitlab-2026-shallow.yml").read_text())
    _migrate(tmp_path)
    assert (
        "acceptance-report:\n  stage: acceptance\n  image: python:3.12\n"
        f'  variables:\n    GIT_DEPTH: "0"{COMMENT}\n  rules:\n'
    ) in path.read_text()


def test_gitlab_job_variables_get_the_key_added(tmp_path: Path) -> None:
    text = (
        (FIXTURES / "gitlab-2026-shallow.yml")
        .read_text()
        .replace("  image: python:3.12\n", "  image: python:3.12\n  variables:\n    FOO: bar\n")
    )
    path = _seed(tmp_path, "gitlab-ci", text)
    _migrate(tmp_path)
    assert f'  variables:\n    GIT_DEPTH: "0"{COMMENT}\n    FOO: bar\n' in path.read_text()
    assert _kind().read_version(path) == 2


def test_a_pinned_line_stays_byte_identical(tmp_path: Path) -> None:
    newer = FrPin(sha="f" * 40, tag="v99.0.0").install_line()
    rc = FrPin(sha="e" * 40, tag="v9.1.0-rc.12").install_line()
    text = (FIXTURES / "github-2026-shallow.yml").read_text()
    text = text.replace(MAIN_SPAN, newer, 1) + f"      - name: again\n        run: {rc}\n"
    path = _seed(tmp_path, "github-actions", text)
    _migrate(tmp_path)
    after = path.read_text()
    assert f"        run: {newer}\n" in after
    assert f"        run: {rc}\n" in after
    assert _kind().read_version(path) == 2


def test_a_flow_style_with_refuses_and_writes_nothing(tmp_path: Path) -> None:
    text = (
        (FIXTURES / "github-2026-main.yml")
        .read_text()
        .replace(
            f"        with:\n          fetch-depth: 0{COMMENT}\n"
            "          persist-credentials: false\n",
            "        with: {fetch-depth: 1}\n",
        )
    )
    path = _seed(tmp_path, "github-actions", text)
    before = path.read_bytes()

    report = _migrate(tmp_path)

    assert path.read_bytes() == before
    (failed,) = report.failed
    assert SCAFFOLD_PATHS["github-actions"] in failed.error or path.name in failed.error
    assert "actions/checkout at line 30" in failed.error
    assert "edit the step into block form" in failed.error
    assert "fr acceptance init --refresh-ci" in failed.error


def test_a_failing_tag_read_writes_nothing(tmp_path: Path, monkeypatch) -> None:
    def broken(tag: str) -> str:
        raise FrPinError("network unreachable")

    monkeypatch.setattr(pin, "default_ls_remote", broken)
    path = _seed(tmp_path, "github-actions", (FIXTURES / "github-2026-main.yml").read_text())
    before = path.read_bytes()

    report = _migrate(tmp_path)

    assert path.read_bytes() == before
    (failed,) = report.failed
    assert pin.tag_for_version(fr.__version__) in failed.error


def test_a_pinned_shallow_file_needs_no_tag_read(tmp_path: Path, monkeypatch) -> None:
    def broken(tag: str) -> str:
        raise AssertionError("the pin is already there; no tag read")

    text = (
        (FIXTURES / "github-2026-shallow.yml")
        .read_text()
        .replace(MAIN_SPAN, FrPin(sha="a" * 40, tag="v9.0.0").install_line())
    )
    path = _seed(tmp_path, "github-actions", text)
    monkeypatch.setattr(pin, "default_ls_remote", broken)
    report = _migrate(tmp_path)
    assert report.ok, report.failed
    assert _kind().read_version(path) == 2


# -- review p1: layouts the line edits must keep valid ------------------------------------

_GL_HEAD = "stages:\n  - acceptance\n\n"
_GL_INSTALL = "    - " + MAIN_SPAN + "\n"


def _gitlab(job_body: str) -> str:
    return _GL_HEAD + "acceptance-report:\n" + job_body


def test_gitlab_variables_go_after_a_multi_line_image_mapping(tmp_path: Path) -> None:
    """p1-r1: `variables:` never splits a nested `image:` mapping."""
    text = _gitlab(
        "  stage: acceptance\n"
        "  image:\n"
        "    name: python:3.14\n"
        '    entrypoint: [""]\n'
        "  before_script:\n" + _GL_INSTALL
    )
    path = _seed(tmp_path, "gitlab-ci", text)
    assert _migrate(tmp_path).ok
    lines = path.read_text().splitlines()
    image = lines.index("  image:")
    assert lines[image + 1 : image + 3] == ["    name: python:3.14", '    entrypoint: [""]']
    assert lines[image + 3] == "  variables:"
    assert lines[image + 4].startswith('    GIT_DEPTH: "0"')
    assert _kind().read_version(path) == 2


def test_gitlab_existing_variables_keep_their_own_indent(tmp_path: Path) -> None:
    """p1-r2: a key added to an existing `variables:` block takes the block's indent."""
    text = _gitlab(
        "    stage: acceptance\n"
        "    variables:\n"
        "        FOO: bar\n"
        "    before_script:\n"
        "        - " + MAIN_SPAN + "\n"
    )
    path = _seed(tmp_path, "gitlab-ci", text)
    assert _migrate(tmp_path).ok
    lines = path.read_text().splitlines()
    var = lines.index("    variables:")
    assert lines[var + 1].startswith('        GIT_DEPTH: "0"')
    assert lines[var + 2] == "        FOO: bar"


def test_a_bom_file_is_owned_and_migrated(tmp_path: Path) -> None:
    """p1-r3: a BOM before the header does not hide the pipeline."""
    body = (FIXTURES / "github-2026-shallow.yml").read_text()
    path = tmp_path / SCAFFOLD_PATHS["github-actions"]
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xef\xbb\xbf" + body.encode())
    assert _kind().owns is not None and _kind().owns(path)
    assert _kind().read_version(path) == 1
    assert _migrate(tmp_path).ok
    assert _kind().read_version(path) == 2


def test_a_non_literal_fetch_depth_refuses_and_writes_nothing(tmp_path: Path) -> None:
    """p1-r4: an expression value is never half-replaced."""
    body = (FIXTURES / "github-2026-main.yml").read_text()
    assert "fetch-depth: 0" in body
    text = body.replace("fetch-depth: 0", "fetch-depth: ${{ inputs.depth }}", 1)
    path = _seed(tmp_path, "github-actions", text)
    report = _migrate(tmp_path)
    assert not report.ok
    assert path.read_text() == text
    assert "--refresh-ci" in str(report.failed[0].error)


def test_crlf_and_a_missing_final_newline_survive(tmp_path: Path) -> None:
    """p1-r6: untouched lines keep CRLF, and an insert at the end keeps the file's ending."""
    body = (FIXTURES / "github-2026-shallow.yml").read_text().rstrip("\n")
    text = body.replace("\n", "\r\n")
    path = _seed(tmp_path, "github-actions", "")
    path.write_bytes(text.encode())
    assert _migrate(tmp_path).ok
    out = path.read_bytes().decode()
    assert "\n" not in out.replace("\r\n", "")
    assert not out.endswith("\n")
    assert _kind().read_version(path) == 2


def test_only_the_shallow_checkouts_change_among_several(tmp_path: Path) -> None:
    """p1-r6: a file with one full and one shallow checkout edits only the shallow one."""
    body = (FIXTURES / "github-2026-main.yml").read_text()
    first = body.index("fetch-depth: 0")
    line_start = body.rindex("\n", 0, first) + 1
    line_end = body.index("\n", first) + 1
    text = body[:line_start] + body[line_end:]  # drop the first job's depth line only
    path = _seed(tmp_path, "github-actions", text)
    before = text.splitlines()
    assert _migrate(tmp_path).ok
    after = path.read_text().splitlines()
    assert len(after) - len(before) == 1
    assert _kind().read_version(path) == 2


# --- hand-written install lines (#1930) ----------------------------------------------

MAIN_URL = "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"


def _github_run(run: str) -> str:
    """The github-2026-main scaffold with its install step's `run:` value replaced."""
    body = (FIXTURES / "github-2026-main.yml").read_text()
    return body.replace(f"run: {MAIN_SPAN}", f"run: {run}")


def _pinned_url() -> str:
    p = _pin()
    return f"git+https://github.com/derio-net/super-fr@{p.sha}#subdirectory=packages/fr"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (
            f'uv tool install --force "{MAIN_URL}"',
            'uv tool install --force "{url}"  # {tag}',
        ),
        (
            f'uv tool install --python 3.12 "{MAIN_URL}"',
            'uv tool install --python 3.12 "{url}"  # {tag}',
        ),
        (
            f'uv tool install "{MAIN_URL}" && fr --version',
            'uv tool install "{url}" && fr --version  # {tag}',
        ),
        (
            f'uv tool install --force --python 3.12 "{MAIN_URL}" && fr --version',
            'uv tool install --force --python 3.12 "{url}" && fr --version  # {tag}',
        ),
        (
            f'uv tool install "{MAIN_URL}"   # the latest fr',
            'uv tool install "{url}"  # {tag}',
        ),
        (
            f"'uv tool install \"{MAIN_URL}\" && fr --version'",
            "'uv tool install \"{url}\" && fr --version'  # {tag}",
        ),
        (
            f'uv tool install --python "3.12" "{MAIN_URL}"',
            'uv tool install --python "3.12" "{url}"  # {tag}',
        ),
        (
            f'uv tool install --python=\'3.12\' --with "it\'s" "{MAIN_URL}"',
            'uv tool install --python=\'3.12\' --with "it\'s" "{url}"  # {tag}',
        ),
    ],
    ids=[
        "force",
        "python",
        "command-after",
        "both",
        "comment",
        "single-quoted",
        "quoted-flag-value",
        "both-quotes",
    ],
)
def test_a_hand_written_install_line_is_pinned_keeping_every_other_byte(
    tmp_path: Path, before: str, after: str
) -> None:
    from fr.acceptance.pin import stale_pin_warning

    text = _github_run(before)
    path = _seed(tmp_path, "github-actions", text)

    report = _migrate(tmp_path)

    assert report.ok, report.failed
    want = after.format(url=_pinned_url(), tag=_pin().tag)
    assert path.read_text() == text.replace(f"run: {before}", f"run: {want}")
    assert _kind().read_version(path) == 2
    assert _kind().validate(path) == []
    warned = stale_pin_warning(tmp_path, "999.0.0")
    assert warned is not None and _pin().tag in warned


@pytest.mark.parametrize(
    "run",
    [
        f'uv tool install "{MAIN_URL}" \\',
        f'uv tool install "{MAIN_URL}" && echo "#1"',
        f"'uv tool install \"{MAIN_URL}\" # note'",
        f'uv tool install "{MAIN_URL}" \'unclosed',
        f'uv tool install --python "3.12 "{MAIN_URL}"',
        f'uv tool install --with "a #b" "{MAIN_URL}"',
    ],
    ids=[
        "continues",
        "hash-in-command",
        "comment-inside-quotes",
        "open-quote",
        "open-quote-before",
        "hash-in-a-flag",
    ],
)
def test_an_install_line_the_edit_cannot_place_refuses_byte_identically(
    tmp_path: Path, run: str
) -> None:
    text = _github_run(run)
    path = _seed(tmp_path, "github-actions", text)
    report = _migrate(tmp_path)
    assert not report.ok
    assert path.read_text() == text


@pytest.mark.parametrize("words", ['"a" ', "'a' ", '"a', "'", " \t"])
def test_a_long_run_of_words_before_the_url_is_read_in_linear_time(words: str) -> None:
    """Twice the words take twice the time: a reading that backtracks takes far more."""
    from time import process_time

    from fr.artifacts.pipeline_text import install_parts

    line = f'uv tool install {words * 200_000}x"{MAIN_URL}"'
    start = process_time()
    install_parts(line)
    assert process_time() - start < 5


def test_repin_moves_only_the_commit_and_tag_of_a_line_with_flags_and_a_command(
    tmp_path: Path,
) -> None:
    old = FrPin(sha="a" * 40, tag="v1.0.0")
    url = f"git+https://github.com/derio-net/super-fr@{old.sha}#subdirectory=packages/fr"
    line = f'uv tool install --force "{url}" && fr --version  # {old.tag}'
    text = _github_run(line)
    path = _seed(tmp_path, "github-actions", text)
    assert _kind().read_version(path) == 2  # pinned, though a command follows the URL

    moved = pin.repin(tmp_path, fr.__version__, ls_remote=pin.default_ls_remote)

    assert moved == [SCAFFOLD_PATHS["github-actions"]]
    want = f'uv tool install --force "{_pinned_url()}" && fr --version  # {_pin().tag}'
    assert path.read_text() == text.replace(line, want)


# --- the GIT_DEPTH a GitLab job gets (#1931) -----------------------------------------

_GL_JOB = "acceptance-report:\n  stage: acceptance\n{body}  script:\n" + _GL_INSTALL


def _gl(top: str, body: str = "") -> str:
    return _GL_HEAD + top + _GL_JOB.format(body=body)


ZERO = '    GIT_DEPTH: "0"\n'


@pytest.mark.parametrize(
    "text",
    [
        _gl(".full:\n  variables:\n" + ZERO + "\n", "  extends: .full\n"),
        _gl(".full:\n  variables:\n" + ZERO + "\n.other:\n  tags: [x]\n\n",
            "  extends: [.other, .full]\n"),
        _gl(".full:\n  variables:\n" + ZERO + "\n.mid:\n  extends: .full\n\n",
            "  extends: .mid\n"),
        _gl(".vars: &vars\n  GIT_DEPTH: \"0\"\n\n", "  variables: *vars\n"),
        _gl(".base: &base\n  variables:\n" + ZERO + "\n", "  <<: *base\n"),
        _gl(".vars: &vars\n  GIT_DEPTH: \"0\"\n\n", "  variables:\n    <<: *vars\n"),
        _gl("variables:\n  GIT_DEPTH: \"0\"\n\n", "  inherit:\n    variables: [GIT_DEPTH]\n"),
        _gl(".full:\n  variables:\n" + ZERO + "\n.shallow:\n  variables:\n"
            '    GIT_DEPTH: "1"\n\n', "  extends: [.shallow, .full]\n"),
    ],
    ids=["extends", "extends-list", "extends-chain", "variables-alias", "job-merge-key",
         "merge-key-in-variables", "inherit-list-with-depth", "last-parent-wins"],
)  # fmt: skip
def test_a_gitlab_job_that_gets_depth_zero_is_version_2_and_unchanged(
    tmp_path: Path, text: str
) -> None:
    text = text.replace(_GL_INSTALL, "    - " + FrPin("b" * 40, "v99.0.0").install_line() + "\n")
    path = _seed(tmp_path, "gitlab-ci", text)
    assert _kind().read_version(path) == 2
    assert _migrate(tmp_path).ok
    assert path.read_text() == text


@pytest.mark.parametrize(
    "text",
    [
        _gl(".a:\n  extends: .b\n\n.b:\n  extends: .a\n\n", "  extends: .a\n"),
        _gl("", "  extends: .nowhere\n"),
        _gl("variables:\n  GIT_DEPTH: \"0\"\n\n", "  inherit:\n    variables: false\n"),
        _gl("variables:\n  GIT_DEPTH: \"0\"\n\n", "  inherit:\n    variables: [OTHER]\n"),
        _gl(".full:\n  variables:\n" + ZERO + "\n", "  extends: .full\n  variables:\n"
            '    GIT_DEPTH: "5"\n'),
    ],
    ids=["cycle", "missing-parent", "inherit-false", "inherit-list-without-depth",
         "own-depth-wins"],
)  # fmt: skip
def test_a_gitlab_job_that_gets_no_depth_zero_gets_its_own_key(tmp_path: Path, text: str) -> None:
    path = _seed(tmp_path, "gitlab-ci", text)
    assert _kind().read_version(path) == 1
    report = _migrate(tmp_path)
    assert report.ok, report.failed
    after = path.read_text()
    job = after[after.index("acceptance-report:") :]
    assert 'GIT_DEPTH: "0"' in job
    assert _kind().read_version(path) == 2


def test_a_nonzero_depth_from_a_parent_gets_the_jobs_own_key(tmp_path: Path) -> None:
    text = _gl('.shallow:\n  variables:\n    GIT_DEPTH: "1"\n\n', "  extends: .shallow\n")
    path = _seed(tmp_path, "gitlab-ci", text)
    assert _migrate(tmp_path).ok
    after = path.read_text()
    job = after[after.index("acceptance-report:") :]
    assert f'  stage: acceptance\n  variables:\n    GIT_DEPTH: "0"{COMMENT}\n' in job
    assert '.shallow:\n  variables:\n    GIT_DEPTH: "1"\n' in after  # the parent is not edited
    assert _kind().read_version(path) == 2


def test_variables_brought_whole_by_a_merge_key_with_a_nonzero_depth_refuse(
    tmp_path: Path,
) -> None:
    """A `variables:` of the job's own would replace the whole merged mapping."""
    text = _gl(".base: &base\n  variables:\n    GIT_DEPTH: \"1\"\n    FOO: bar\n\n",
               "  <<: *base\n")  # fmt: skip
    path = _seed(tmp_path, "gitlab-ci", text)
    report = _migrate(tmp_path)
    assert not report.ok
    assert "merge key" in str(report.failed)
    assert path.read_text() == text


def test_a_reference_tag_is_read_as_nothing(tmp_path: Path) -> None:
    text = _gl(".full:\n  variables:\n" + ZERO + "\n",
               "  extends: .full\n  rules:\n    - !reference [.rules, x]\n")  # fmt: skip
    text = text.replace(_GL_INSTALL, "    - " + FrPin("b" * 40, "v99.0.0").install_line() + "\n")
    path = _seed(tmp_path, "gitlab-ci", text)
    assert _kind().read_version(path) == 2


def test_text_that_is_not_yaml_is_read_by_its_lines(tmp_path: Path) -> None:
    """The lines see the top-level depth the job does not override; YAML would refuse."""
    text = _gl('variables:\n  GIT_DEPTH: "0"\n\n', "  tags: [unclosed\n")
    text = text.replace(MAIN_SPAN, FrPin("b" * 40, "v99.0.0").install_line())
    path = _seed(tmp_path, "gitlab-ci", text)
    assert _kind().read_version(path) == 2


@pytest.mark.parametrize("ci_type", ["gitlab-ci", "github-actions"])
def test_text_that_is_not_yaml_is_not_edited(tmp_path: Path, ci_type: str) -> None:
    """Nothing can tell what an edit did to it."""
    era = "gitlab-2026-shallow.yml" if ci_type == "gitlab-ci" else "github-2026-shallow.yml"
    text = (FIXTURES / era).read_text() + "x: [unclosed\n"
    said = _refused(tmp_path, ci_type, text)
    assert "no YAML" in said and "line" in said


# --- the edit is checked before it is written -----------------------------------------

_FORCE = f'uv tool install --force "{MAIN_URL}"'


def _steps(step: str, checkout: str = "        with:\n          fetch-depth: 0\n") -> str:
    """A GitHub pipeline of one checkout and the step *step*, given from its `- ` on."""
    return (
        "name: acceptance-report\non: push\njobs:\n  a:\n    steps:\n"
        f"      - uses: actions/checkout@v4\n{checkout}      - {step}\n"
    )


def _refused(root: Path, ci_type: str, text: str) -> str:
    """What the migration says when it refuses the pipeline *text*, which it leaves alone."""
    path = _seed(root, ci_type, "")
    path.write_bytes(text.encode())
    report = _migrate(root)
    assert not report.ok, path.read_text()
    assert path.read_bytes() == text.encode()
    said = str(report.failed[0].error)
    assert "cannot place the edit" in said and "--refresh-ci" in said, said
    return said


@pytest.mark.parametrize(
    "step",
    [
        f"run: >\n          {_FORCE}\n          && fr --version",
        f"run: {_FORCE}\n          && fr --version",
        f"run: 'cd x &&\n          {_FORCE}\n          && fr --version'",
        f"run: !sh >\n          {_FORCE}\n          && fr --version",
    ],
    ids=["folded", "plain", "quoted", "folded-under-an-unknown-tag"],
)
def test_a_comment_that_would_fall_inside_a_multi_line_scalar_refuses(
    tmp_path: Path, step: str
) -> None:
    """There the comment is text of the command, or ends the scalar: what follows is lost."""
    _refused(tmp_path, "github-actions", _steps(step))


def test_an_install_line_of_a_literal_block_is_pinned_between_its_neighbours(
    tmp_path: Path,
) -> None:
    text = _steps(
        f"run: |\n          cd x\n          {_FORCE} && fr --help\n          fr --version"
    )
    text += "env:\n  ? [a, b]\n  : c\n"  # a key that is no string stops nothing
    path = _seed(tmp_path, "github-actions", text)
    report = _migrate(tmp_path)
    assert report.ok, report.failed
    want = f'uv tool install --force "{_pinned_url()}" && fr --help  # {_pin().tag}'
    assert path.read_text() == text.replace(f"{_FORCE} && fr --help", want)


def test_a_crlf_line_with_a_command_after_the_url_is_pinned_and_keeps_its_ending(
    tmp_path: Path,
) -> None:
    text = _steps(f"run: |\n          {_FORCE} && fr --help\n          fr --version")
    path = _seed(tmp_path, "github-actions", "")
    path.write_bytes(text.replace("\n", "\r\n").encode())
    assert _migrate(tmp_path).ok
    want = f'uv tool install --force "{_pinned_url()}" && fr --help  # {_pin().tag}'
    after = text.replace(f"{_FORCE} && fr --help", want).replace("\n", "\r\n")
    assert path.read_bytes() == after.encode()


@pytest.mark.parametrize(
    "step",
    [
        f"run: >-\n          {_FORCE}",
        f"run: >\n          cd x &&\n          {_FORCE}",
        f"run: >\n          cd x\n\n          {_FORCE}\n\n          fr --version",
    ],
    ids=["alone", "last", "its-own-paragraph"],
)
def test_an_install_that_ends_a_line_of_a_folded_block_is_pinned(tmp_path: Path, step: str) -> None:
    """The folded text has the comment at the end of a line of the command, where it is one."""
    text = _steps(step)
    path = _seed(tmp_path, "github-actions", text)
    report = _migrate(tmp_path)
    assert report.ok, report.failed
    want = f'uv tool install --force "{_pinned_url()}"  # {_pin().tag}'
    assert path.read_text() == text.replace(_FORCE, want)
    assert _kind().read_version(path) == 2


def test_two_fr_urls_on_one_line_refuse(tmp_path: Path) -> None:
    """One comment cannot name the tag of both."""
    _refused(tmp_path, "github-actions", _steps(f"run: {_FORCE} && {_FORCE}"))


def test_a_pinned_url_does_not_hide_an_unpinned_one_on_its_line(tmp_path: Path) -> None:
    line = f"{_FORCE} && {_pin().install_line()}"
    _refused(tmp_path, "github-actions", _steps(f"run: {line}"))


@pytest.mark.parametrize(
    ("ci_type", "text"),
    [
        ("gitlab-ci", _gl("", '  variables:\n    "GIT_DEPTH": "5"\n')),
        ("gitlab-ci", _gl("", '  "variables":\n    FOO: bar\n')),
        ("gitlab-ci", _gl("", '  variables:\n    GIT_DEPTH:\n      value: "5"\n')),
        ("github-actions", _steps(f"run: {_FORCE}", '        with:\n          "fetch-depth": 1\n')),
        ("github-actions", _steps(f"run: {_FORCE}", '        "with":\n          path: x\n')),
    ],
    ids=["quoted-depth", "quoted-variables", "depth-mapping", "quoted-fetch-depth", "quoted-with"],
)
def test_a_key_the_lines_do_not_see_refuses_rather_than_being_written_twice(
    tmp_path: Path, ci_type: str, text: str
) -> None:
    _refused(tmp_path, ci_type, text)


def test_a_merged_variables_block_is_not_replaced_when_its_dates_cannot_be_read(
    tmp_path: Path,
) -> None:
    """A date no calendar has stops the reading of the values, not of the structure."""
    text = _gl(
        ".base: &base\n  variables:\n    FOO: bar\n\n.when:\n  day: 2026-13-45\n\n", "  <<: *base\n"
    )
    _refused(tmp_path, "gitlab-ci", text)


@pytest.mark.parametrize("pinned", [True, False])
def test_an_edit_that_leaves_version_1_names_the_job(tmp_path: Path, pinned: bool) -> None:
    """The lines see the depth of the first `variables:`; YAML takes the last."""
    text = _gl("", '  variables:\n    GIT_DEPTH: "0"\n  variables:\n    FOO: bar\n')
    text = _with_pin(text) if pinned else text
    said = _refused(tmp_path, "gitlab-ci", text)
    line = 1 + max(i for i, at in enumerate(text.splitlines()) if at == "  variables:")
    assert "job acceptance-report without full history" in said
    assert f"line {line} writes the key variables a second time" in said


def test_a_refusal_names_a_command_that_runs(tmp_path: Path) -> None:
    """The gate would refuse the bare command with the same message."""
    text = _gl("", "  tags: [unclosed\n")
    assert "`FR_SKIP_MIGRATION=1 fr acceptance init" in _refused(tmp_path, "gitlab-ci", text)


@pytest.mark.parametrize(
    ("empty", "filled"),
    [
        ("GIT_DEPTH:", 'GIT_DEPTH: "0"'),
        ("GIT_DEPTH: ", 'GIT_DEPTH: "0"'),
        ("GIT_DEPTH:  # all of it", 'GIT_DEPTH: "0"  # all of it'),
    ],
    ids=["bare", "blank", "comment"],
)
def test_an_empty_git_depth_gets_its_value(tmp_path: Path, empty: str, filled: str) -> None:
    text = _gl("", f"  variables:\n    {empty}\n    FOO: bar\n")
    path = _seed(tmp_path, "gitlab-ci", text)
    report = _migrate(tmp_path)
    assert report.ok, report.failed
    assert f"  variables:\n    {filled}\n    FOO: bar\n" in path.read_text()
    assert _kind().read_version(path) == 2


@pytest.mark.parametrize(
    ("checkout", "after"),
    [
        ("        with:\n          fetch-depth:\n", "        with:\n          fetch-depth: 0\n"),
        ("        with:\n", f"        with:\n          fetch-depth: 0{COMMENT}\n"),
    ],
    ids=["fetch-depth", "with"],
)
def test_an_empty_checkout_key_gets_its_value(tmp_path: Path, checkout: str, after: str) -> None:
    path = _seed(tmp_path, "github-actions", _steps(f"run: {_FORCE}", checkout))
    report = _migrate(tmp_path)
    assert report.ok, report.failed
    assert after in path.read_text()
    assert _kind().read_version(path) == 2


# --- `extends:` over many jobs ---------------------------------------------------------


def _version_of(tmp_path: Path, text: str) -> int | None:
    """The version of *text* with its fr install pinned, so that the depth alone decides."""
    text = text.replace(_GL_INSTALL, "    - " + FrPin("b" * 40, "v99.0.0").install_line() + "\n")
    return _kind().read_version(_seed(tmp_path, "gitlab-ci", text))


@pytest.mark.parametrize(("depth", "version"), [("0", 2), ("5", 1)])
def test_a_long_chain_of_extends_is_read_to_its_end(
    tmp_path: Path, depth: str, version: int
) -> None:
    chain = "".join(f".j{i}:\n  extends: .j{i + 1}\n" for i in range(3000))
    top = f'{chain}.j3000:\n  variables:\n    GIT_DEPTH: "{depth}"\n'
    assert _version_of(tmp_path, _gl(top, "  extends: .j0\n")) == version


def test_parents_that_share_ancestors_are_each_read_once(tmp_path: Path) -> None:
    """Every job names two that share the next two: 2^60 paths, 120 jobs."""
    top = "".join(
        f".a{i}:\n  extends: [.a{i + 1}, .b{i + 1}]\n.b{i}:\n  extends: [.a{i + 1}, .b{i + 1}]\n"
        for i in range(60)
    )
    text = _gl(top + '.a60:\n  variables:\n    GIT_DEPTH: "0"\n', "  extends: .a0\n")
    assert _version_of(tmp_path, text) == 2


@pytest.mark.parametrize("first", [".a", ".b"])
def test_a_cycle_of_extends_does_not_hide_the_parent_beside_it(tmp_path: Path, first: str) -> None:
    top = (
        f".a:\n  extends: [.full, .b]\n\n.b:\n  extends: [.b, .a]\n\n.full:\n  variables:\n{ZERO}\n"
    )
    assert _version_of(tmp_path, _gl(top, f"  extends: {first}\n")) == 2


@pytest.mark.parametrize(("said", "version"), [("false", 1), ("[GIT_DEPTH]", 2)])
def test_an_inherit_that_comes_through_extends_decides_for_the_job(
    tmp_path: Path, said: str, version: int
) -> None:
    top = (
        'variables:\n  GIT_DEPTH: "0"\n\n'
        f".base:\n  inherit:\n    variables: {said}\n\n.mid:\n  extends: .base\n\n"
    )
    assert _version_of(tmp_path, _gl(top, "  extends: .mid\n")) == version


# --- which jobs get an install, and which top-level keys are no job ----------------------

_BEFORE = "  before_script:\n" + _GL_INSTALL
_REPORT = "acceptance-report:\n  stage: acceptance\n{body}  script:\n    - fr acceptance check\n"


def _shared(top: str, body: str = "", rest: str = "") -> str:
    """A GitLab pipeline whose job holds no install line of its own: *top* does."""
    return _GL_HEAD + top + "\n" + _REPORT.format(body=body) + rest


def _migrated(tmp_path: Path, text: str) -> str:
    path = _seed(tmp_path, "gitlab-ci", text)
    assert _kind().read_version(path) == 1
    report = _migrate(tmp_path)
    assert report.ok, report.failed
    assert _kind().read_version(path) == 2
    return path.read_text()


def _with_pin(text: str) -> str:
    return text.replace(MAIN_SPAN, _pin().install_line())


_DEPTH_BLOCK = f'  variables:\n    GIT_DEPTH: "0"{COMMENT}\n'

_SHARED_TOPS = {
    "default": "default:\n" + _BEFORE,
    "global": "before_script:\n" + _GL_INSTALL,
    "global-at-column-0": f"before_script:\n- {MAIN_SPAN}\n",
    "default-through-an-anchor": (
        f".install: &install\n  - {MAIN_SPAN}\n\ndefault:\n  before_script: *install\n"
    ),
}


@pytest.mark.parametrize("top", _SHARED_TOPS.values(), ids=_SHARED_TOPS)
def test_a_shared_before_script_gives_the_report_job_the_depth(tmp_path: Path, top: str) -> None:
    """The depth goes into the job: `default:` takes no `variables:`."""
    text = _shared(top)
    want = _with_pin(text).replace("  stage: acceptance\n", f"  stage: acceptance\n{_DEPTH_BLOCK}")
    assert _migrated(tmp_path, text) == want


@pytest.mark.parametrize("head", ["", "spec:\n  inputs: {}\n---\n"], ids=["plain", "spec-header"])
@pytest.mark.parametrize(
    "job",
    [
        'lint:\n  variables:\n    GIT_DEPTH: "1"\n  script:\n    - make\n',
        'lint:\n  variables: {GIT_DEPTH: "1"}\n  script:\n    - make\n',
        "lint: {script: [make]}\n",
        "build:\n  <<: *vars\n  script:\n    - make\n",
        'test:unit:\n  variables:\n    GIT_DEPTH: "20"\n  script:\n    - fr status\n',
        'lint:\n  variables: {GIT_DEPTH: "1"}\n'
        "  before_script: [!reference [default, before_script], npm ci]\n",
        ".x:\n  before_script: [!reference [default, before_script], npm ci]\n\n"
        'lint:\n  extends: .x\n  variables: {GIT_DEPTH: "1"}\n',
    ],
    ids=[
        "own-depth",
        "own-depth-in-flow",
        "one-line",
        "merge-key",
        "runs-fr",
        "adds-to-it",
        "extends-one-that-adds",
    ],
)
def test_another_job_keeps_what_it_has_under_a_shared_install(
    tmp_path: Path, head: str, job: str
) -> None:
    """Its install comes only from a `before_script:` that every job shares."""
    top = ".vars: &vars\n  variables:\n    FOO: bar\n\n" + _SHARED_TOPS["default"]
    text = head + _shared(top, rest="\n" + job)
    want = _with_pin(text).replace("  stage: acceptance\n", f"  stage: acceptance\n{_DEPTH_BLOCK}")
    assert _migrated(tmp_path, text) == want


def test_a_one_line_job_with_an_install_is_refused_by_name(tmp_path: Path) -> None:
    top = f".install: &install\n  - {MAIN_SPAN}\n"
    text = _shared(top, "  before_script: *install\n", "\nstatus: {before_script: *install}\n")
    assert "job status" in _refused(tmp_path, "gitlab-ci", text)


def test_a_job_that_merges_its_variables_is_refused_after_a_spec_header(tmp_path: Path) -> None:
    top = ".vars: &vars\n  variables:\n    FOO: bar\n\n" + _SHARED_TOPS["default"]
    text = "spec:\n  inputs: {}\n---\n" + _shared(top, "  <<: *vars\n")
    assert "job acceptance-report" in _refused(tmp_path, "gitlab-ci", text)


@pytest.mark.parametrize(
    "body",
    [
        "  before_script: []\n",
        "  inherit:\n    default: false\n",
        "  inherit:\n    default: [image]\n",
        "  extends: .own\n",
        "  trigger: other/project\n",
    ],
    ids=["own-before-script", "inherit-false", "inherit-list-without-it", "a-parents", "trigger"],
)
def test_a_job_that_shuts_the_shared_before_script_out_needs_no_depth(
    tmp_path: Path, body: str
) -> None:
    top = ".own:\n  before_script:\n    - make\n\n" + _SHARED_TOPS["default"]
    text = _shared(top, rest=f"\nother:\n{body}  needs: []\n").replace(
        "  stage: acceptance\n", '  stage: acceptance\n  variables:\n    GIT_DEPTH: "0"\n'
    )
    assert _migrated(tmp_path, text) == _with_pin(text)


@pytest.mark.parametrize(
    "body",
    ["  inherit:\n    default: [before_script]\n", "  inherit:\n    default: true\n"],
    ids=["list-with-it", "true"],
)
def test_a_job_that_lets_the_shared_before_script_in_gets_the_depth(
    tmp_path: Path, body: str
) -> None:
    assert _DEPTH_BLOCK in _migrated(tmp_path, _shared(_SHARED_TOPS["default"], body))


@pytest.mark.parametrize("top", _SHARED_TOPS.values(), ids=_SHARED_TOPS)
def test_a_pinned_shared_install_with_full_history_is_version_2(tmp_path: Path, top: str) -> None:
    text = _with_pin(_shared(top, '  variables:\n    GIT_DEPTH: "0"\n'))
    path = _seed(tmp_path, "gitlab-ci", text)
    assert _kind().read_version(path) == 2
    assert _migrate(tmp_path).ok
    assert path.read_text() == text


@pytest.mark.parametrize(
    ("top", "body"),
    [
        (f".install: &install\n  - {MAIN_SPAN}\n", "  before_script: *install\n"),
        (f".install: &install\n  - {MAIN_SPAN}\n", "  before_script:\n    - *install\n"),
        (f".install: &install\n- {MAIN_SPAN}\n", "  before_script: *install\n"),
        (f".x:\n  y: &install\n    before_script:\n      - {MAIN_SPAN}\n", "  <<: *install\n"),
    ],
    ids=["alias", "alias-in-a-list", "column-0-list", "merge-key"],
)
def test_an_install_that_an_alias_or_a_merge_key_brings_gives_the_job_the_depth(
    tmp_path: Path, top: str, body: str
) -> None:
    after = _migrated(tmp_path, _shared(top, body))
    assert _DEPTH_BLOCK in after[after.index("acceptance-report:") :]


def test_a_template_with_the_install_gives_its_depth_to_the_jobs_that_take_it(
    tmp_path: Path,
) -> None:
    """The template is edited, and the job that merges it gets the depth with the rest."""
    text = _shared(".base: &base\n" + _BEFORE, "  <<: *base\n")
    assert _migrated(tmp_path, text) == _with_pin(text).replace(
        ".base: &base\n", f".base: &base\n{_DEPTH_BLOCK}"
    )
    text = _shared(".base:\n" + _BEFORE, "  extends: .base\n")
    assert _migrated(tmp_path, text) == _with_pin(text).replace(
        ".base:\n", f".base:\n{_DEPTH_BLOCK}"
    )


@pytest.mark.parametrize("key", ["image", "cache", "workflow", "spec", "default"])
def test_a_top_level_keyword_with_a_mapping_is_no_job(tmp_path: Path, key: str) -> None:
    top = f"{key}:\n  name: |\n    {MAIN_SPAN}\n"
    text = _shared(top, "  before_script: []\n")
    assert _migrated(tmp_path, text) == _with_pin(text)


_SPEC = "spec:\n  inputs: {}\n---\n"


@pytest.mark.parametrize("before", ["", "# a pipeline\n---\n"])
def test_a_pipeline_after_a_spec_header_is_read_as_yaml(tmp_path: Path, before: str) -> None:
    text = before + _SPEC + _shared(_SHARED_TOPS["default"])
    want = _with_pin(text).replace("  stage: acceptance\n", f"  stage: acceptance\n{_DEPTH_BLOCK}")
    assert _migrated(tmp_path, text) == want


@pytest.mark.parametrize(
    "body",
    [
        f"  after_script:\n    - >\n      {MAIN_SPAN}\n      && fr acceptance check\n",
        '  variables:\n    "GIT_DEPTH": "5"\n',
    ],
    ids=["a-comment-in-a-folded-string", "a-key-written-twice"],
)
def test_an_edit_after_a_spec_header_is_checked(tmp_path: Path, body: str) -> None:
    said = _refused(tmp_path, "gitlab-ci", _SPEC + _gl("", body))
    assert "more than the pin and the depth" in said


@pytest.mark.parametrize(
    "script",
    ["[!reference [.x, script], fr acceptance check]", "!reference [.y, script]"],
    ids=["in-a-list", "through-another"],
)
def test_an_install_that_a_reference_brings_gives_the_job_the_depth(
    tmp_path: Path, script: str
) -> None:
    top = f".x:\n  script:\n{_GL_INSTALL}\n.y:\n  script:\n    - !reference [.x, script]\n"
    text = _shared(top).replace("  script:\n    - fr acceptance check\n", f"  script: {script}\n")
    assert script in text
    after = _migrated(tmp_path, text)
    assert _DEPTH_BLOCK in after[after.index("acceptance-report:") :]


@pytest.mark.parametrize("top", ["default", "global"])
def test_the_report_job_that_adds_to_the_shared_install_gets_the_depth(
    tmp_path: Path, top: str
) -> None:
    path = "[default, before_script]" if top == "default" else "[before_script]"
    body = f"  before_script:\n    - !reference {path}\n    - make\n"
    assert _DEPTH_BLOCK in _migrated(tmp_path, _shared(_SHARED_TOPS[top], body))


@pytest.mark.parametrize("alias", ["*shared", "[*shared, npm ci]", "[*line, npm ci]"])
@pytest.mark.parametrize("where", ["default", "global"])
def test_a_job_that_repeats_the_shared_install_through_an_alias_keeps_its_depth(
    tmp_path: Path, where: str, alias: str
) -> None:
    top = f"before_script: &shared\n  - &line {MAIN_SPAN}\n"
    top = top if where == "global" else "default:\n  " + top.replace("\n  -", "\n    -")
    job = f'\nlint:\n  variables: {{GIT_DEPTH: "1"}}\n  before_script: {alias}\n'
    text = _shared(top, rest=job)
    want = _with_pin(text).replace("  stage: acceptance\n", f"  stage: acceptance\n{_DEPTH_BLOCK}")
    assert _migrated(tmp_path, text) == want


@pytest.mark.parametrize("top", ["default", "global"])
@pytest.mark.parametrize("deep", [False, True], ids=["a-parent", "a-parents-parent"])
def test_a_report_job_whose_template_adds_to_the_shared_install_gets_the_depth(
    tmp_path: Path, top: str, deep: bool
) -> None:
    path = "[default, before_script]" if top == "default" else "[before_script]"
    base = f".base:\n  before_script:\n    - !reference {path}\n    - npm ci\n\n"
    base += ".mid:\n  extends: .base\n\n" if deep else ""
    text = _shared(base + _SHARED_TOPS[top], f"  extends: {'.mid' if deep else '.base'}\n")
    after = _migrated(tmp_path, text)
    assert _DEPTH_BLOCK in after[after.index("acceptance-report:") :]
    assert after.count("GIT_DEPTH") == 1


@pytest.mark.parametrize("extends", [".base", "[.base, .other]"], ids=["its-own", "a-parents"])
def test_a_report_job_whose_depth_hides_that_of_the_installing_template_is_edited(
    tmp_path: Path, extends: str
) -> None:
    shallow = '  variables:\n    GIT_DEPTH: "20"\n'
    top = f".base:\n{_BEFORE}\n.other:\n{shallow}"
    text = _shared(top, f"  extends: {extends}\n" + (shallow if extends == ".base" else ""))
    after = _migrated(tmp_path, text)
    assert 'GIT_DEPTH: "0"' in after[after.index("acceptance-report:") :]
    assert '.other:\n  variables:\n    GIT_DEPTH: "20"\n' in after


def test_a_reference_to_itself_or_to_nothing_ends(tmp_path: Path) -> None:
    top = ".x:\n  script: !reference [.x, script]\n  variables: !reference [.no, where]\n"
    _migrated(tmp_path, _gl(top + "\n"))


def test_a_depth_that_a_reference_brings_is_read(tmp_path: Path) -> None:
    top = '.x:\n  variables:\n    GIT_DEPTH: "0"\n\n'
    text = _gl(top, "  variables: !reference [.x, variables]\n")
    assert _migrated(tmp_path, text) == _with_pin(text)


def test_a_long_line_at_column_0_is_read_in_linear_time() -> None:
    from time import process_time

    from fr.artifacts.pipeline_text import consumer_pipeline_facts

    lines = ["a" + " " * 200_000 + "x", "a" + ":x" * 200_000, "a: " * 1 + ": " * 200_000]
    start = process_time()
    consumer_pipeline_facts("\n".join(lines), "gitlab-ci")
    assert process_time() - start < 5


# --- no job loses a variable ------------------------------------------------------------


@pytest.mark.parametrize("order", ["*base, *vars", "*vars, *base"])
@pytest.mark.parametrize("when", ["", ".when:\n  day: 2026-13-45\n\n"], ids=["plain", "a-bad-date"])
def test_an_edit_that_would_take_a_merged_variable_from_a_job_refuses(
    tmp_path: Path, order: str, when: str
) -> None:
    """A `variables:` in the template with the install would hide the one `.vars` brings."""
    top = f"{when}.base: &base\n{_BEFORE}\n.vars: &vars\n  variables:\n    FOO: bar\n"
    assert "acceptance-report" in _refused(
        tmp_path, "gitlab-ci", _shared(top, f"  <<: [{order}]\n")
    )


def test_an_edit_whose_variables_cannot_be_read_refuses(tmp_path: Path) -> None:
    said = _refused(tmp_path, "gitlab-ci", _gl(".x:\n  ? [a, b]\n  : c\n\n"))
    assert "unhashable key" in said and "line" in said


def test_a_pin_alone_touches_no_variable_that_cannot_be_read(tmp_path: Path) -> None:
    top = '.x:\n  ? [a, b]\n  : c\n\nvariables:\n  GIT_DEPTH: "0"\n\n'
    assert _migrated(tmp_path, _gl(top)) == _with_pin(_gl(top))


def test_a_parents_variables_stay_beside_the_jobs_new_depth(tmp_path: Path) -> None:
    text = _shared(
        ".vars:\n  variables:\n    FOO: bar\n\n" + _SHARED_TOPS["default"], "  extends: .vars\n"
    )
    assert _DEPTH_BLOCK in _migrated(tmp_path, text)
