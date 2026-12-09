"""CI tripwire (spec 2026-12-09-quiet-cutover R47): the artifact root has one spelling.

`fr.artifacts.paths.ARTIFACT_ROOT` is the one place the root's literal sits. A test, a
source module, a script, a hook or a plugin that needs the root names it through that
constant (Python), `fr settings paths --shell` (shell scenarios) or one marked fallback
line (hooks, the OpenCode plugin, which `test_tripwire_artifact_paths.py` pins). The
rename in phase 3 then moves one value and fails nothing here.

What is NOT code, and so exempt until phase 3: comments, docstrings and help text, workflow
YAML, and the prose of skills, agents, rules and docs. What stays exempt for good is named
below, each class with its reason.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT

from tests.unit.test_tripwire_artifact_paths import violations

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]

# Exempt for good: a file whose SUBJECT is the old root or a frozen reader of it.
EXEMPT_FOR_GOOD: dict[str, str] = {
    "tests/unit/test_tripwire_artifact_paths.py": "plants the literal to test its detector",
    "tests/unit/test_tripwire_artifact_root.py": "plants the literal to test this detector",
    "tests/unit/test_artifact_root_constant.py": "pins today's value of the constant",
    "tests/unit/test_run_cursor_fixtures.py": "sha-pinned captured cursors",
    "scripts/codemod-artifact-root.py": "the codemod's own rules (deleted at the phase's end)",
}
EXEMPT_PREFIXES_FOR_GOOD: dict[str, str] = {
    "tests/fixtures/run_cursors/": "cursors captured and pinned by sha",
    "tests/fixtures/github_rest/": "captures of the forge's REST answers",
    "tests/fixtures/transcripts/": "captures of harness transcripts",
    "tests/fixtures/usage/": "captures of harness session records",
    "tests/scenarios/fixtures/ci-evidence/": "captures of CI evidence",
}
# Exempt until phase 3 renames the root: text a script prints for an operator to copy.
EXEMPT_UNTIL_PHASE_3: dict[str, str] = {
    "scripts/install.sh": "prints a settings.json hook hint (prose for a manual edit)",
}
# A script or a TypeScript test that cannot import `fr.artifacts.paths` keeps its own copy of
# the value, on ONE line of this shape, and `test_every_copy_equals_the_constant` pins it.
PINNED_COPIES: dict[str, str] = {
    "scripts/ci_lane.py": r'^ARTIFACT_ROOT = "([^"]+)"$',
    "scripts/release.py": r'^ARTIFACT_ROOT = "([^"]+)"$',
    "packages/fr-opencode-plugin/test/artifact-root.ts": (
        r'^export const ARTIFACT_ROOT = "([^"]+)";$'
    ),
}
_SCANNED_PY = ("tests", "packages", "plugins", "scripts", ".github")
_SKIP_DIRS = {"node_modules", ".venv", "__pycache__", ".git"}
_FALLBACK = "fr-paths-fallback"
_SEGMENTS = re.compile(r"""["']docs["']\s*,\s*["']superpowers["']""")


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


def python_offenders(source: str, root: str = ARTIFACT_ROOT) -> list[int]:
    """Lines of a Python source that spell *root* in code (a bare `"superpowers"` is a kind
    key elsewhere, and is not this tripwire's)."""
    return [
        line for line, what in violations(source, root, acceptance=False) if what != "'superpowers'"
    ]


def line_offenders(text: str, root: str = ARTIFACT_ROOT) -> list[int]:
    """Lines of a shell or TypeScript source that spell *root* outside a comment line and
    outside a marked fallback line."""
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        code = line.strip()
        if code.startswith(("#", "//", "*", "/*")) or _FALLBACK in line:
            continue
        if root not in line and not _SEGMENTS.search(line):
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
    for path in _files(".sh", ".ts", roots=("tests", "scripts", "packages/fr-opencode-plugin")):
        rel = _rel(path)
        if _exempt(rel):
            continue
        lines = line_offenders(_without_pinned_copy(rel, path.read_text()))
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


_PLANTED_PY = '''
"""docs/superpowers in a docstring is prose."""
# docs/superpowers in a comment is prose
A = "docs/superpowers/plans"
B = f"docs/superpowers/{x}"
C = root / "docs" / "superpowers"
D = KIND_DIRS["superpowers"]
'''


def test_the_python_detector_flags_code_and_skips_prose() -> None:
    assert python_offenders(_PLANTED_PY) == [4, 5, 6]


def test_the_line_detector_skips_comments_and_marked_fallbacks() -> None:
    text = (
        "# docs/superpowers is prose\n"
        'x="$R/docs/superpowers/plans"\n'
        '[ -d "$1/docs/superpowers" ] && true  # fr-paths-fallback\n'
        "// docs/superpowers in a ts comment\n"
        "const p = `${t}/docs/superpowers`;\n"
    )
    assert line_offenders(text) == [2, 5]


def test_every_copy_equals_the_constant() -> None:
    for rel, pattern in PINNED_COPIES.items():
        found = re.findall(pattern, (REPO_ROOT / rel).read_text(), flags=re.MULTILINE)
        assert found == [ARTIFACT_ROOT], f"{rel} holds {found}, the constant is {ARTIFACT_ROOT}"


def test_the_exemptions_name_files_that_exist() -> None:
    for rel in EXEMPT_FOR_GOOD:
        if rel == "scripts/codemod-artifact-root.py":
            continue  # deleted at the phase's close
        assert (REPO_ROOT / rel).exists(), rel
    for rel in EXEMPT_UNTIL_PHASE_3:
        assert (REPO_ROOT / rel).exists(), rel
    for prefix in EXEMPT_PREFIXES_FOR_GOOD:
        assert (REPO_ROOT / prefix).is_dir(), prefix


def test_the_tripwire_reads_its_root_from_the_constant() -> None:
    assert re.search(r"docs/\w+", ARTIFACT_ROOT)
    assert python_offenders('X = "docs/x/plans"\n', "docs/x") == [1]
