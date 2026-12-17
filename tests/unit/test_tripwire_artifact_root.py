"""CI tripwire (spec 2026-12-09-quiet-cutover R47): the artifact root has one spelling.

`fr.artifacts.paths.ARTIFACT_ROOT` is the one place the root's literal sits. A test, a
source module, a script, a hook or a plugin that needs the root names it through that
constant (Python), `fr settings paths --shell` (shell scenarios) or one marked fallback
line (hooks, the OpenCode plugin, which `test_tripwire_artifact_paths.py` pins). The
rename in phase 3 then moves one value and fails nothing here.

Since phase 3 the prose follows too: `test_no_prose_names_the_old_root` holds comments,
docstrings, help text, workflow YAML and the prose of skills, agents and rules to the same
rule. What stays exempt for good is named below, each class with its reason.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT

from tests.unit.test_tripwire_artifact_paths import spells, violations

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]

# Exempt for good: a file whose SUBJECT is the old root or a frozen reader of it.
EXEMPT_FOR_GOOD: dict[str, str] = {
    "tests/unit/test_tripwire_artifact_paths.py": "plants the literal to test its detector",
    "tests/unit/test_tripwire_artifact_root.py": "plants the literal to test this detector",
    "tests/unit/test_layout.py": "pins every path of the layout, written out",
    "tests/unit/test_artifact_root_constant.py": "pins today's value of the constant",
    "tests/unit/test_artifact_root_rename.py": "pins the value and the old root's map",
    "tests/unit/test_run_cursor_fixtures.py": "sha-pinned captured cursors",
    "scripts/install.sh": "the PostToolUse hook command it installs is a heredoc that cannot "
    "carry a marker, and it must name both roots to run with no fr to ask",
    "packages/fr/src/fr/artifacts/matrix_fragments.py": "frozen reader of the retired v5 "
    "matrix: it inlines the root that shape was written under",
    "packages/fr/src/fr/placement/old_layout.py": "frozen reader of the old placement layout: "
    "it inlines both roots a branch was written under",
}
EXEMPT_PREFIXES_FOR_GOOD: dict[str, str] = {
    "tests/fixtures/run_cursors/": "cursors captured and pinned by sha",
    "tests/fixtures/old_layout/": "what a released fr answered, captured",
    "tests/fixtures/github_rest/": "captures of the forge's REST answers",
    "tests/fixtures/transcripts/": "captures of harness transcripts",
    "tests/fixtures/usage/": "captures of harness session records",
    "tests/scenarios/fixtures/ci-evidence/": "captures of CI evidence",
    "tests/fixtures/triage/": "captures of the forge's issues",
    "tests/fixtures/acceptance/matrix_v5_excerpt.yaml": "the retired matrix's frozen shape",
}
# Static fixture text that holds the root as inert content: no reader judges the spelling, and
# the dry flip of the constant passes with it unchanged. A fixture a reader DOES judge holds
# `{{ARTIFACT_ROOT}}` instead and is read through `tests/fixture_loader.py`.
INERT_FIXTURE_PREFIXES: dict[str, str] = {
    "tests/fixtures/plans/": "plan documents parsed as text; the path is a `**Spec:**` line",
    "tests/fixtures/rework/": "rework headers parsed as text",
    "tests/fixtures/configs/": "dispatch settings whose `save_to` no reader opens",
    "tests/fixtures/usage/hermes/": "the builder of a captured harness database",
    "tests/fixtures/plan_folders/": "plan folders parsed as text; their `spec:` path is not opened",
    "tests/fixtures/specs/": "spec documents parsed as text",
}
_STATIC_DIRS = ("tests/fixtures", "tests/unit/fixtures", "tests/scenarios/fixtures")
_STATIC_SUFFIXES = frozenset({".md", ".yaml", ".yml", ".json", ".jsonl", ".txt", ".toml"})
# Exempt until phase 3 renames the root: text a script prints for an operator to copy.
EXEMPT_UNTIL_PHASE_3: dict[str, str] = {}
# The only files that may name the OLD root (`docs/superpowers`) anywhere, prose included: the
# constant and the rename. Any other line that must (an either-root reader) carries the marker.
OLD_ROOT_FILES: dict[str, str] = {
    "packages/fr/src/fr/artifacts/paths.py": "owns OLD_ARTIFACT_ROOT",
    "packages/fr/src/fr/artifacts/root_rename.py": "the rename itself",
    "packages/fr-harness-core/test/artifact-root.ts": "the TypeScript tests' one copy of "
    "OLD_ARTIFACT_ROOT",
}
_PROSE_ROOTS = ("packages", "plugins", "scripts", ".github")
_PROSE_SUFFIXES = frozenset({".py", ".sh", ".ts", ".md", ".yaml", ".yml", ".json", ".toml"})
# A script or a TypeScript test that cannot import `fr.artifacts.paths` keeps its own copy of
# the value, on ONE line of this shape, and `test_every_copy_equals_the_constant` pins it.
PINNED_COPIES: dict[str, str] = {
    "scripts/ci_lane.py": r'^ARTIFACT_ROOT = "([^"]+)"$',
    "scripts/release_program.py": r'^ARTIFACT_ROOT = "([^"]+)"$',
    "scripts/changes.py": r'^ARTIFACT_ROOT = "([^"]+)"$',
    "packages/fr-harness-core/test/artifact-root.ts": (
        r'^export const ARTIFACT_ROOT = "([^"]+)";$'
    ),
}
_SCANNED_PY = ("tests", "packages", "plugins", "scripts", ".github")
_SKIP_DIRS = {"node_modules", ".venv", "__pycache__", ".git"}
_FALLBACK = "fr-paths-fallback"


def _segments_join(root: str) -> re.Pattern[str]:
    """`"docs", "<last segment>"` as separate string arguments, for *root*."""
    head, _, tail = root.rpartition("/")
    return re.compile(rf"""["']{re.escape(head)}["']\s*,\s*["']{re.escape(tail)}["']""")


def _exempt(rel: str) -> bool:
    return (
        rel in EXEMPT_FOR_GOOD
        or rel in EXEMPT_UNTIL_PHASE_3
        or rel.startswith(tuple(EXEMPT_PREFIXES_FOR_GOOD))
    )


def _without_pinned_copy(rel: str, text: str) -> str:
    """*text* with the one line that is the file's pinned copy of the value blanked."""
    pattern = PINNED_COPIES.get(rel)
    if pattern is None:
        return text
    return re.sub(pattern, "", text, flags=re.MULTILINE)


def _files(*suffixes: str, roots: tuple[str, ...] = _SCANNED_PY) -> list[Path]:
    out: list[Path] = []
    for top in roots:
        base = REPO_ROOT / top
        for path in sorted(base.rglob("*")):
            if (
                path.is_file()
                and path.suffix in suffixes
                and not _SKIP_DIRS.intersection(path.parts)
            ):
                out.append(path)
    return out


def _rel(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


CAPTURED_MARK = "fr-captured-root"
"""A Python line that must spell the root because a capture it compares with does, says so."""


def python_offenders(source: str, root: str = ARTIFACT_ROOT) -> list[int]:
    """Lines of a Python source that spell *root* in code, but for a line marked as a captured
    root. The root's bare last segment (`superpowers`, later `fr`) is a kind key or an
    ordinary word elsewhere, so a string that is exactly it is not this tripwire's."""
    text = source.splitlines()
    bare = repr(root.rsplit("/", 1)[-1])
    return [
        line
        for line, what in violations(source, root, acceptance=False)
        if what != bare and CAPTURED_MARK not in text[line - 1]
    ]


_COMMENT_LINE = re.compile(r"^(#|//|/\*|\*\s|\*/$|\*$)")
_MARKED_IN_COMMENT = re.compile(r"(#|//)[^\n]*" + re.escape(_FALLBACK))


def line_offenders(text: str, root: str = ARTIFACT_ROOT) -> list[int]:
    """Lines of a shell or TypeScript source that spell *root* outside a comment line and
    outside a marked fallback line (the marker counts only inside a trailing comment). A
    shell `case` arm such as `*/<root>/plans/*)` is code, not a comment."""
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        code = line.strip()
        if _COMMENT_LINE.match(code) or _MARKED_IN_COMMENT.search(line):
            continue
        if not spells(line, (root,)) and not _segments_join(root).search(line):
            continue
        out.append(number)
    return out


def _scan() -> dict[str, list[int]]:
    found: dict[str, list[int]] = {}
    for path in _files(".py"):
        rel = _rel(path)
        if _exempt(rel) or rel == "packages/fr/src/fr/artifacts/paths.py":
            continue
        lines = python_offenders(_without_pinned_copy(rel, path.read_text()))
        if lines:
            found[rel] = lines
    for path in _files(
        ".sh",
        ".ts",
        roots=(
            "tests",
            "scripts",
            "plugins",
            "packages/fr-opencode-plugin",
            "packages/fr-harness-core",
            "packages/fr-omp-extension",
        ),
    ):
        rel = _rel(path)
        if _exempt(rel):
            continue
        lines = line_offenders(_without_pinned_copy(rel, path.read_text()))
        if lines:
            found[rel] = lines
    for top in _STATIC_DIRS:
        for path in sorted((REPO_ROOT / top).rglob("*")):
            rel = _rel(path)
            if (
                not path.is_file()
                or path.suffix not in _STATIC_SUFFIXES
                or _exempt(rel)
                or rel.startswith(tuple(INERT_FIXTURE_PREFIXES))
            ):
                continue
            lines = line_offenders(path.read_text(errors="replace"))
            if lines:
                found[rel] = lines
    return found


def test_no_file_spells_the_artifact_root() -> None:
    offenders = _scan()
    assert not offenders, (
        f"{len(offenders)} file(s) spell `{ARTIFACT_ROOT}` in code; name it through "
        "`fr.artifacts.paths.ARTIFACT_ROOT`, or `fr settings paths --shell` in a scenario:\n"
        + "\n".join(f"  {rel}: {lines[:8]}" for rel, lines in sorted(offenders.items()))
    )


PLANTED_ROOT = (
    "docs/superpowers"  # the planted sources below spell this root, whatever the constant
)
_PLANTED_PY = '''
"""docs/superpowers in a docstring is prose."""
# docs/superpowers in a comment is prose
A = "docs/superpowers/plans"
B = f"docs/superpowers/{x}"
C = root / "docs" / "superpowers"
D = KIND_DIRS["superpowers"]
'''


def test_a_shell_case_arm_is_code_and_a_marker_outside_a_comment_does_not_count() -> None:
    text = (
        "case $f in\n"
        "  */docs/superpowers/plans/*) ok;;\n"
        '  x="docs/superpowers" fr-paths-fallback\n'
        "esac\n"
    )
    assert line_offenders(text, PLANTED_ROOT) == [2, 3]


def test_a_planted_docs_fr_root_is_caught_without_flooding_on_a_plain_fr() -> None:
    planted = (
        'A = "fr"\n'
        'B = "docs/fr/plans"\n'
        'C = {"fr": 1}\n'
        'D = root / "docs" / "fr"\n'
        'E = KIND_DIRS["fr"]\n'
    )
    assert python_offenders(planted, "docs/fr") == [2, 4]


def test_a_line_marked_as_a_captured_root_is_allowed() -> None:
    marked = f'X = "docs/superpowers/specs/x.md"  # {CAPTURED_MARK}: the capture holds it\n'
    assert python_offenders(marked, PLANTED_ROOT) == []


def test_the_python_detector_flags_code_and_skips_prose() -> None:
    assert python_offenders(_PLANTED_PY, PLANTED_ROOT) == [4, 5, 6]


def test_the_line_detector_skips_comments_and_marked_fallbacks() -> None:
    text = (
        "# docs/superpowers is prose\n"
        'x="$R/docs/superpowers/plans"\n'
        '[ -d "$1/docs/superpowers" ] && true  # fr-paths-fallback\n'
        "// docs/superpowers in a ts comment\n"
        "const p = `${t}/docs/superpowers`;\n"
    )
    assert line_offenders(text, PLANTED_ROOT) == [2, 5]


def test_every_copy_equals_the_constant() -> None:
    for rel, pattern in PINNED_COPIES.items():
        found = re.findall(pattern, (REPO_ROOT / rel).read_text(), flags=re.MULTILINE)
        assert found == [ARTIFACT_ROOT], f"{rel} holds {found}, the constant is {ARTIFACT_ROOT}"


def test_the_exemptions_name_files_that_exist() -> None:
    for rel in EXEMPT_FOR_GOOD:
        assert (REPO_ROOT / rel).exists(), rel
    for rel in EXEMPT_UNTIL_PHASE_3:
        assert (REPO_ROOT / rel).exists(), rel
    for prefix in (*EXEMPT_PREFIXES_FOR_GOOD, *INERT_FIXTURE_PREFIXES):
        assert (REPO_ROOT / prefix).exists(), prefix


def test_the_tripwire_reads_its_root_from_the_constant() -> None:
    assert re.search(r"docs/\w+", ARTIFACT_ROOT)
    assert python_offenders('X = "docs/x/plans"\n', "docs/x") == [1]


def old_root_lines(text: str, old: str = "docs/superpowers") -> list[int]:
    """Lines naming the old root, but for one carrying the fallback marker."""
    return [
        n for n, line in enumerate(text.splitlines(), 1) if old in line and _FALLBACK not in line
    ]


def test_no_prose_names_the_old_root() -> None:
    found: dict[str, list[int]] = {}
    for top in _PROSE_ROOTS:
        for path in sorted((REPO_ROOT / top).rglob("*")):
            rel = _rel(path)
            if (
                not path.is_file()
                or path.suffix not in _PROSE_SUFFIXES
                or _SKIP_DIRS.intersection(path.parts)
                or rel in OLD_ROOT_FILES
                or rel in EXEMPT_FOR_GOOD
            ):
                continue
            lines = old_root_lines(path.read_text(errors="replace"))
            if lines:
                found[rel] = lines
    assert not found, (
        "name the root through `fr.artifacts.paths` or say `docs/fr`; an either-root reader "
        f"marks its line `{_FALLBACK}`:\n"
        + "\n".join(f"  {rel}: {lines[:8]}" for rel, lines in sorted(found.items()))
    )


def test_the_old_root_detector_honours_the_marker() -> None:
    text = "a docs/superpowers b\nok\nc docs/superpowers # fr-paths-fallback\n"
    assert old_root_lines(text) == [1]
