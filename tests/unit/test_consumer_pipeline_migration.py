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


def test_an_unmatchable_install_line_refuses_byte_identically(tmp_path: Path) -> None:
    """p1-r6: an install line the edit cannot place refuses and leaves the file as it was."""
    body = (FIXTURES / "github-2026-main.yml").read_text()
    text = body.replace(MAIN_SPAN, MAIN_SPAN.replace("install ", "install --force ") + " && true")
    path = _seed(tmp_path, "github-actions", text)
    report = _migrate(tmp_path)
    assert not report.ok
    assert path.read_text() == text
