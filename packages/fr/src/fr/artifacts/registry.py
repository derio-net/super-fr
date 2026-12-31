"""The artifact registry — the ONE place that enumerates artifact kinds.

Spec: `docs/fr/specs/2026-08-30-artifact-migration-framework-design.md`
§3.A. A node's installed `fr` changes whenever the plugin updates, mid-flight;
the artifacts on disk do not change with it. So every generated artifact
declares the version it was written for, and the migration runner (Phase 2),
the trigger (Phase 3) and the validator (Phase 7) all read that declaration
through this module.

Three properties this module exists to guarantee:

1. **An absent stamp means version 1.** Not an error, not "unknown". Every
   artifact in the wild today predates this framework, so absence *is* the
   pre-framework era — and is itself information. No flag day.
2. **Archived artifacts are excluded.** No locator reaches
   `docs/fr/implemented/**`: those record what shipped, and rewriting
   them would falsify history (spec §2 non-goals). The live locators are
   rooted at the live directories, so the archive is unreachable by
   construction; `iter_artifact_paths` re-checks anyway, because a future
   locator edit is exactly the mistake that would go unnoticed. The single
   exception is not a locator: the `drop-vk-version` plan repair
   (`fr.artifacts.plan_vk_version`, spec 2026-11-12-remove-vk-compat R11),
   authorised by the operator, reaches archived `_meta.yaml` files through its
   own `Repair.extra_locators`, repair-only. Nothing here yields them.
3. **Writing a stamp disturbs nothing else.** These run against files an
   operator has open. Every writer edits the carrier line *textually* and
   leaves every other byte — comments, key order, blank lines — alone. A
   round-trip through `yaml.safe_dump` would silently normalise all three, so
   no writer here re-serialises a parsed document.

Adding a kind means adding one entry to `ARTIFACT_KINDS` — including its
structure validator (spec §3.F), so a kind cannot be registered without one.
Nothing outside this module may enumerate kinds
(`tests/unit/test_tripwire_artifact_kinds.py`).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.paths import FEATURES_DIR, RECORDS_SUFFIX, closed_out, placement_bound, repo_glob
from fr.artifacts.structure import (
    validate_agents,
    validate_change,
    validate_consumer_pipeline,
    validate_epic,
    validate_feature,
    validate_followup,
    validate_fragment,
    validate_gate_pass,
    validate_isolation_allow,
    validate_journal,
    validate_matrix,
    validate_models_config,
    validate_ops,
    validate_plan,
    validate_plan_config,
    validate_probes,
    validate_profiles,
    validate_quiet_config,
    validate_record,
    validate_run,
    validate_settings_location,
    validate_spec,
    validate_tester_results,
    validate_trackers_config,
    validate_usage,
    validate_verification_config,
    validate_workflow_config,
)
from fr.artifacts.text import read_utf8
from fr.config import migrate as _moves

PRE_FRAMEWORK_VERSION = 1
"""What an artifact with no stamp reads as (spec §3.A)."""

ARCHIVE_SEGMENT = "implemented"
"""Path segment marking the frozen archive; no locator may reach it."""


class ArtifactError(Exception):
    """Base for every artifact-registry failure."""


class UnknownArtifactKindError(ArtifactError):
    """Raised for a kind name the registry does not carry."""


class ArtifactStampError(ArtifactError):
    """Raised when an artifact's stamp is present but unreadable."""


@dataclass(frozen=True)
class ArtifactKind:
    """One artifact kind: what it is, where it lives, how it is stamped."""

    name: str
    current_version: int
    """The version this `fr` writes. An artifact below it is stale."""
    locator: str
    """Glob relative to the repo root. Never reaches the archive."""
    stamp: str
    """Human description of the carrier, for messages and `--dry-run` output."""
    read_stamp: Callable[[Path], int | None]
    """The version the artifact DECLARES, or `None` when it declares none.

    `None` is not an error and not "unknown" — it is the pre-framework era
    (property 1), and `read_version` below turns it into
    `PRE_FRAMEWORK_VERSION`. The two are kept distinct because the migration
    runner needs the distinction: a chain gap over a version an artifact
    *declared* is a bug in the registry, while a gap over a version nobody ever
    wrote is a data problem with one file (runner invariant 3)."""
    write_version: Callable[[Path, int], None]
    validate: Callable[[Path], list[str]]
    """Structural validation for this kind (spec §3.F), from
    `fr.artifacts.structure`: returns one human-readable message per problem
    and an empty list when the artifact is valid. Every kind carries one —
    "every version ships a structure validator" is only true if a new kind
    cannot be registered without one."""
    owns: Callable[[Path], bool] | None = None
    """Which of the locator's matches are this kind's, when a glob cannot say it
    exactly; `None` owns every match. The `agents` kind is the two files fr ships, not
    every `fr-*.md` a repo keeps beside them (p7-r5)."""
    retired: bool = False
    """No `fr` reads this kind any more: its last migration deleted it (spec
    `2026-11-04-repo-feature-settings-design` R19, the matrix). Any file still
    under the locator is stale, and `fr validate artifacts` says so."""
    locators: tuple[str, ...] = ()
    """Every path this kind is globbed at, the last one equal to `locator`; empty for a
    kind whose `locator` is its one place. A kind that MOVED (spec
    2026-11-19-event-driven-a-la-carte S1 §D) lists every locator it has had, oldest
    first, and a location-stamped kind (`location_stamp`) reads its version from which
    of them a file matched. A kind with a content stamp may list several fixed paths,
    whose order means nothing (`consumer-pipeline`, spec 2026-12-02-consumer-ci-pin R2)."""
    viewed_as_itself: bool = False
    """A read across features (`fr.artifacts.view`) reads every file of the view kind of
    this same name as this kind, and migrates it in memory (`view._registry_kind`). The
    view kinds whose files map otherwise (`run`, `plan`, the journals) say so there."""
    roots: Callable[[Path, int], list[Path]] | None = None
    """Where `locators[i]` (or `locator`, as index 0, for a kind with no `locators`) is
    globbed for the checkout at the given repo root; None is the repo root. A moved
    kind's newest locator is rooted at the configuration space (`fr.config.space`)."""
    clean: tuple[str, ...] = ()
    """Where the placement branch keeps it under quiet and stealth (spec
    2026-12-12-fr-branch-layout R3): the kinds `fr.artifacts.layout` calls it, each with the
    file of it that is this artifact (`plan:ops.yaml`), or its own file when none is named.
    Nothing globs a placement-bound `locator` there, and a kind with none is on no placement
    branch."""
    pinned_at: int | None = None
    """The stamp a run ticket's digest of a file of this kind is computed under, whatever the
    file's own (`as_pinned`): the version tickets were first released with. A stamp-only hop then
    moves no input of a held unit, and a digest an older fr pinned stays valid (spec
    2026-12-batch-review-convergence R18). Never moved: a held ticket would no longer match.
    None: its bytes are pinned as they are."""
    stamp_span: Callable[[str], tuple[int, int] | None] | None = None
    """Where the version stands in a file's text; needed by `pinned_at`."""

    def read_version(self, path: Path) -> int:
        """The version `path` is on — `PRE_FRAMEWORK_VERSION` when unstamped."""
        declared = self.read_stamp(path)
        return PRE_FRAMEWORK_VERSION if declared is None else declared

    @property
    def all_locators(self) -> tuple[str, ...]:
        """Every locator this kind is globbed at, oldest first."""
        return self.locators or (self.locator,)


# --- location stamps (moved kinds, S1 §D) ----------------------------------
#
# A kind that moved and has no stamp of its own carries its version in WHERE it is: the
# file at its first locator is version 1, at its second version 2. Writing the stamp is
# the move itself, so the writer is a no-op (the runner never stamps a relocating hop).


def location_stamp(*locators: str) -> Callable[[Path], int | None]:
    """The stamp reader of a kind moved through *locators* (oldest first): the 1-based
    index of the NEWEST locator the path matches, so a more specific new locator
    (`.fr/settings.yaml`) wins over an old one it also matches (`settings.yaml`)."""
    patterns = tuple(f"**/{loc}" for loc in locators)

    def read(path: Path) -> int | None:
        for i in range(len(patterns) - 1, -1, -1):
            if Path(path).full_match(patterns[i]):
                return i + 1
        raise ArtifactStampError(
            f"{path}: at none of this kind's locations ({', '.join(locators)})"
        )

    return read


def no_stamp_write(path: Path, version: int) -> None:
    """A location-stamped kind's stamp writer: the move is the stamp (S1 §D.2)."""
    del path, version


# --- YAML-carried stamps (plan / run / matrix) ---------------------------
#
# Read through `yaml.safe_load` (correct for any scalar style); write by line
# surgery (byte-stable). The two halves deliberately do not share a code path:
# reading wants a parser, writing must not use one.

if TYPE_CHECKING:
    from fr.artifacts.paths import ArtifactSpace

_TOP_LEVEL_KEY = "schema_version"

_BOM = "\ufeff"


def read_verbatim(path: Path) -> tuple[str, str]:
    """`(bom, body)` — the file's bytes as text, with NOTHING normalised.

    `Path.read_text()` is wrong for every writer in this module (review
    r5-e10). It opens in universal-newline mode, so a CRLF artifact comes back
    with `\n` and the writer then rewrites the WHOLE file with LF endings — a
    diff the operator never made, in a commit that says "migrate". It also
    leaves a UTF-8 BOM as an invisible first character, which made
    `^schema_version:` fail to match line 1, so the stamp was inserted a second
    time above the BOM.

    Splitting the BOM off explicitly lets every reader parse clean text and
    every writer put the mark back exactly where it was.
    """
    text = read_utf8(path)
    if text.startswith(_BOM):
        return _BOM, text[len(_BOM) :]
    return "", text


def split_lines(text: str) -> list[str]:
    """`text`'s lines, each keeping its own ending — split on `\\n` ONLY.

    Never `str.splitlines`: it also breaks on `\\x0c`, `\\x1c`, U+2028 and
    friends, which YAML reads as ordinary characters inside a comment, so the
    tail of such a comment would be matched as a key of its own (super-fr#806).
    """
    return [ln for ln in re.split(r"(?<=\n)", text) if ln]


def _dominant_newline(text: str) -> str:
    """The line ending to give a line this module ADDS. CRLF only when the
    file is already CRLF, so a mixed file is not made more mixed."""
    return "\r\n" if "\r\n" in text else "\n"


def _yaml_read_key(path: Path, key: str) -> int | None:
    _, text = read_verbatim(path)
    try:
        data: Any = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ArtifactStampError(f"{path}: not valid YAML, cannot read `{key}`: {e}") from e
    if data is not None and not isinstance(data, dict):
        # Not "unstamped": no migration turns a list into this kind, and
        # reading it as version 1 sent the gate off to migrate a file it
        # could never migrate (#812 — a scratch phase list under .records/).
        raise ArtifactStampError(f"{path}: top level must be a mapping, got {type(data).__name__}")
    if data is None or key not in data:
        return None
    return _coerce_version(data[key], path, key)


def _coerce_version(value: object, path: Path, carrier: str) -> int:
    # `isinstance(True, int)` is True in Python; a YAML `yes` must not read as 1.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ArtifactStampError(f"{path}: `{carrier}` must be an integer, got {value!r}")
    if value < 1:
        raise ArtifactStampError(f"{path}: `{carrier}` must be >= 1, got {value!r}")
    return value


def _insertion_index(lines: list[str]) -> int:
    """Where a new top-level key goes: after a `---` document start and after
    any leading comment/blank block, so a file's header comment stays on top."""
    i = 0
    if i < len(lines) and lines[i].rstrip() == "---":
        i += 1
    while i < len(lines) and (not lines[i].strip() or lines[i].lstrip().startswith("#")):
        i += 1
    return i


def _yaml_write_key(path: Path, key: str, version: int) -> None:
    bom, text = read_verbatim(path)
    lines = split_lines(text)
    pattern = re.compile(rf"^{re.escape(key)}\s*:")
    for i, line in enumerate(lines):
        if pattern.match(line):
            # Preserve the original line ending EXACTLY — `\r\n` stays `\r\n`,
            # and a final line with none stays without one.
            newline = line[len(line.rstrip("\r\n")) :]
            lines[i] = f"{key}: {version}{newline}"
            write_text_atomic(path, bom + "".join(lines))
            return
    at = _insertion_index(lines)
    lines.insert(at, f"{key}: {version}{_dominant_newline(text)}")
    write_text_atomic(path, bom + "".join(lines))


def _read_yaml_stamp(path: Path) -> int | None:
    return _yaml_read_key(path, _TOP_LEVEL_KEY)


def _read_gate_pass_stamp(path: Path) -> int | None:
    """The `gate-pass` kind's version (spec 2026-12-09-gates-and-queue R29d, review p3-r6):
    version 2 only adds `skips:`, so a file that holds none is the same at 1 and at 2. fr
    writes such a file at 1, which a released fr at 1 reads, and reads it as current; a file
    stamped 1 that holds `skips:` stays at 1 for the hop to refuse."""
    declared = _read_yaml_stamp(path)
    if declared not in (None, 1):
        return declared
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError, UnicodeDecodeError, yaml.YAMLError:
        return declared
    if isinstance(data, dict) and not data.get("skips"):
        return 2
    return declared


def _write_yaml_stamp(path: Path, version: int) -> None:
    _yaml_write_key(path, _TOP_LEVEL_KEY, version)


_YAML_STAMP_RE = re.compile(rf"^{_TOP_LEVEL_KEY}[ \t]*:[ \t]*(\d+)", re.MULTILINE)


def _yaml_stamp_span(text: str) -> tuple[int, int] | None:
    m = _YAML_STAMP_RE.search(text)
    return m.span(1) if m else None


# --- journal: an HTML comment on the first line --------------------------
#
# NOT the spec table's literal `<!-- fr:journal schema=N -->`: that string
# starts with `fr.journal.model._DELIM_PREFIX` (`"<!-- fr:journal "`), so
# `parse_journal` would read it as an ENTRY delimiter and raise
# `JournalParseError: missing required field: 'kind'` on every stamped journal.
# One character moves it out of the way (space -> hyphen) while keeping the
# spec's shape: a header comment, invisible in rendered Markdown, on line 1.

# `[ \t]*`, never `\s*`: under `re.MULTILINE` a `\s` matches `\n` too, so a
# trailing `\s*$` runs past the stamp's own line and the re-stamping writer
# below then deletes every blank line that followed it — silently, and against
# this module's property 3 ("writing a stamp disturbs nothing else").
#
# Anchored to the FIRST NON-BLANK LINE (review r5-c5). `re.MULTILINE` matched
# the stamp anywhere in the file, including inside a fenced code block — and a
# journal entry that QUOTES a stamp (this framework's own journal does exactly
# that) was then read as declaring that version, and the writer rewrote the
# quoted line instead of the real header. The stamp is a header comment on line
# 1 by definition; anything further down is prose about a stamp, not a stamp.
# No `^`: this pattern is applied with `Pattern.match(text, start, end)`, which
# already anchors at `start`. `^` would additionally require `start == 0` (it
# is not a MULTILINE pattern), so a journal with a blank line before its stamp
# read as unstamped.
_JOURNAL_STAMP_RE = re.compile(r"<!--[ \t]*fr:journal-schema=(\d+)[ \t]*-->[ \t]*$")


def _first_non_blank(text: str) -> tuple[int, int] | None:
    """`(start, end)` of the first non-blank line, or `None` for a blank file."""
    offset = 0
    for line in split_lines(text):
        stripped = line.rstrip("\r\n")
        if stripped.strip():
            return offset, offset + len(stripped)
        offset += len(line)
    return None


def _journal_stamp_match(text: str) -> re.Match[str] | None:
    span = _first_non_blank(text)
    if span is None:
        return None
    start, end = span
    return _JOURNAL_STAMP_RE.match(text, start, end)


def _journal_stamp_span(text: str) -> tuple[int, int] | None:
    m = _journal_stamp_match(text)
    return m.span(1) if m else None


def _journal_stamp_line(version: int) -> str:
    return f"<!-- fr:journal-schema={version} -->"


def _read_journal_stamp(path: Path) -> int | None:
    _, text = read_verbatim(path)
    m = _journal_stamp_match(text)
    if m is None:
        return None
    return _coerce_version(int(m.group(1)), path, "fr:journal-schema")


def _write_journal_stamp(path: Path, version: int) -> None:
    # `read_verbatim`, not `read_text` (review r5-e10). The reader already used
    # it, so a BOM'd journal READ its stamp fine while this writer saw the BOM
    # as the first character, failed to match the stamp behind it, and prepended
    # a SECOND one — leaving a file with two stamps declaring two versions. And
    # `read_text` normalises CRLF, so writing one line rewrote every line ending
    # in the file.
    bom, text = read_verbatim(path)
    m = _journal_stamp_match(text)
    if m is not None:
        write_text_atomic(
            path, bom + text[: m.start()] + _journal_stamp_line(version) + text[m.end() :]
        )
        return
    write_text_atomic(path, bom + _journal_stamp_line(version) + _dominant_newline(text) + text)


# --- spec: YAML front matter ---------------------------------------------
#
# Specs are hand-written Markdown that starts at `# Title`. Front matter is
# added only when stamping, and only at the very top: a `---` further down is
# a horizontal rule, not a delimiter.

_SPEC_KEY = "fr_schema"
# `\r?\n`, not `\n` (review r5-e10). A CRLF spec's front matter did not match
# at all, so `_read_spec_stamp` reported "unstamped" for a file that plainly
# carried `fr_schema:` — and `_write_spec_stamp` then prepended a SECOND front
# matter block above the first. The artifact stayed "stale" forever, gaining
# one more block per migration.
_FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


def _read_front_matter_key(path: Path, key: str) -> int | None:
    """The integer `key` in `path`'s leading front matter, `None` when absent."""
    _, text = read_verbatim(path)
    m = _FRONT_MATTER_RE.match(text)
    if m is None:
        return None
    try:
        data: Any = yaml.safe_load(m.group(1))
    except yaml.YAMLError as e:
        raise ArtifactStampError(f"{path}: front matter is not valid YAML: {e}") from e
    if not isinstance(data, dict) or key not in data:
        return None
    return _coerce_version(data[key], path, key)


def set_front_matter_key(text: str, key: str, version: int, *, append: bool = False) -> str:
    """`text` with `key: version` in its leading front matter, nothing else moved.

    An existing `key` line is rewritten in place; a missing one is added at the
    top of the block, or at its end with `append` (the `agents` kind keeps
    `name` first, as Claude Code's agent files do). Text with no front matter
    gains a block holding only the key. Pure, so `fr.agents.render_agent` and
    the stamp writers share it."""
    m = _FRONT_MATTER_RE.match(text)
    nl = _dominant_newline(text)
    if m is None:
        return f"---{nl}{key}: {version}{nl}---{nl}" + text
    block = m.group(1)
    # `[^\r\n]*` rather than `.*$`: `.` matches `\r`, so on a CRLF spec the
    # substitution swallowed the carriage return and left ONE line of the block
    # with a bare LF (review r5-e10).
    pattern = re.compile(rf"^{re.escape(key)}\s*:[^\r\n]*", re.MULTILINE)
    if pattern.search(block):
        new_block = pattern.sub(f"{key}: {version}", block, count=1)
    elif append:
        new_block = f"{block}{nl}{key}: {version}"
    else:
        new_block = f"{key}: {version}{nl}{block}"
    return text[: m.start(1)] + new_block + text[m.end(1) :]


def _write_front_matter_key(path: Path, key: str, version: int, *, append: bool = False) -> None:
    bom, text = read_verbatim(path)
    write_text_atomic(path, bom + set_front_matter_key(text, key, version, append=append))


def _read_spec_stamp(path: Path) -> int | None:
    return _read_front_matter_key(path, _SPEC_KEY)


def _write_spec_stamp(path: Path, version: int) -> None:
    _write_front_matter_key(path, _SPEC_KEY, version)


def _spec_stamp_span(text: str) -> tuple[int, int] | None:
    block = _FRONT_MATTER_RE.match(text)
    if block is None:
        return None
    m = re.compile(rf"^{_SPEC_KEY}[ \t]*:[ \t]*(\d+)", re.MULTILINE).search(
        text, block.start(1), block.end(1)
    )
    return m.span(1) if m else None


# --- epic: YAML front matter, like a spec ----------------------------------
#
# An epic (spec `2026-11-29-epics-architect-design` R1) is a Markdown file whose
# front matter always exists (`issue:` lives there), stamped by the same key a
# spec uses.

_EPIC_KEY = "fr_schema"


def _read_epic_stamp(path: Path) -> int | None:
    return _read_front_matter_key(path, _EPIC_KEY)


def _write_epic_stamp(path: Path, version: int) -> None:
    _write_front_matter_key(path, _EPIC_KEY, version)


# --- agents: the repo's copy of fr's two dispatched agents ----------------
#
# `.claude/agents/fr-spec-reviewer.md` and `fr-phase-executor.md` (spec
# `2026-10-07-cloud-triage-design` §H, R19): the canonical plugin agents with
# one added front-matter key. Rendered by `fr.agents`; the migration and the
# repair live in `fr.artifacts.agents_kind`.

AGENTS_STAMP_KEY = "fr_artifact_version"


def _is_shipped_agent(path: Path) -> bool:
    """One of the agents fr ships: a repo's own `fr-helper.md` is not the kind's (p7-r5)."""
    from fr.agents import AGENT_NAMES

    return path.stem in AGENT_NAMES


def _read_agents_stamp(path: Path) -> int | None:
    return _read_front_matter_key(path, AGENTS_STAMP_KEY)


def _write_agents_stamp(path: Path, version: int) -> None:
    _write_front_matter_key(path, AGENTS_STAMP_KEY, version, append=True)


# --- consumer-pipeline: a consumer repo's scaffolded acceptance pipeline ----
#
# The pipeline `fr acceptance init` wrote at one of `fr.acceptance.ci.SCAFFOLD_PATHS`
# (spec `2026-12-02-consumer-ci-pin-design` R2, R3). Its version is read from its
# content, never from a stamp key: 2 when every super-fr install line is pinned
# (`fr.acceptance.pin.PIN_RE`) and the file checks out full history, else 1. The text
# model is `fr.artifacts.pipeline_text`; the 1 -> 2 migration
# `fr.artifacts.consumer_pipeline`.


def _consumer_pipeline_paths() -> tuple[str, ...]:
    from fr.acceptance.ci import SCAFFOLD_PATHS

    return (
        SCAFFOLD_PATHS["github-actions"],
        SCAFFOLD_PATHS["gitea-actions"],
        SCAFFOLD_PATHS["gitlab-ci"],
    )


def _consumer_pipeline_facts(path: Path) -> Any:
    from fr.artifacts.pipeline_text import facts_of_file

    return facts_of_file(path, read_utf8(path))


def _is_consumer_pipeline(path: Path) -> bool:
    """A pipeline fr scaffolded: the header or the GitLab job, plus a super-fr install
    line (R2). Any other file at a scaffold path is never the kind's."""
    try:
        facts = _consumer_pipeline_facts(path)
    except OSError, UnicodeDecodeError:
        return False
    return facts is not None and bool(facts.owned)


def _read_consumer_pipeline_stamp(path: Path) -> int | None:
    """2 when every install line is pinned and the file checks out full history (R3)."""
    facts = _consumer_pipeline_facts(path)
    if facts is None:
        raise ArtifactStampError(f"{path}: not at a consumer pipeline's scaffold path")
    return int(facts.version)


def _verify_consumer_pipeline_stamp(path: Path, version: int) -> None:
    """The content is the stamp, so nothing is written: the file must already read as
    `version`, or the migration that claims to have moved it did not finish."""
    got = _read_consumer_pipeline_stamp(path)
    if got != version:
        raise ArtifactStampError(f"{path}: reads as consumer-pipeline {got}, not {version}")


def _read_feature_stamp(path: Path) -> int | None:
    return _yaml_read_key(path, "fr_schema")


def _write_feature_stamp(path: Path, version: int) -> None:
    _yaml_write_key(path, "fr_schema", version)


# --- the registry --------------------------------------------------------


def _nowhere(_repo_root: Path, _index: int) -> list[Path]:
    """The roots of a kind that only the placement branch holds: none under `repo`."""
    return []


ARTIFACT_KINDS: Mapping[str, ArtifactKind] = {
    kind.name: kind
    for kind in (
        ArtifactKind(
            name="plan",
            # The plan-folder schema version, which ALREADY means "the version
            # this artifact was written for" and already owns a migration chain
            # (`fr migrate v1-to-v2`). The framework reads that field rather
            # than adding a second one: `PlanMeta` is `extra="forbid"`, so a
            # new key would make every stamped plan unparseable.
            current_version=2,
            locator=repo_glob("plan", "*/_meta.yaml"),
            clean=("plan:_meta.yaml",),
            stamp="`schema_version` in `_meta.yaml`",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_plan,
            pinned_at=2,
            stamp_span=_yaml_stamp_span,
        ),
        ArtifactKind(
            name="journal",
            # 2: the `owed` entry kind (spec `2026-10-11-debt-engine-design` §E,
            # R20), migration `fr.artifacts.journal_owed` — stamp-only.
            # 3: the `op` entry kind (spec `2026-10-22-fr-ops-design` §D, R17),
            # migration `fr.artifacts.journal_op` — stamp-only.
            # 4: the `lens` entry kind (spec `2026-11-12-review-lenses-design`
            # §3.B, R4), migration `fr.artifacts.journal_lens` — stamp-only.
            # 5: the `epic` scope and its `supersedes`/`imported` decision tokens (spec
            # `2026-11-29-epics-architect-design` R5), migration
            # `fr.artifacts.journal_epic_scope` — stamp-only.
            # 6: the gate `devops` is `ops-post` in a `gate=` token and the exit baseline
            # (spec `2026-12-09-gates-and-queue` R29b, R57), migration
            # `fr.artifacts.gate_names`, a text rewrite inside the file.
            # 7: `same-as` on a finding that came back (spec
            # `2026-12-batch-review-convergence` R16), migration `fr.artifacts.journal_same_as`
            # — stamp-only.
            # 8: `head`, `text`, `harness` and `model` in an `op` entry's body (spec
            # `2026-12-batch-premerge-ops-coverage` R11, R15), migration
            # `fr.artifacts.journal_op_binding` — stamp-only.
            current_version=8,
            locator=repo_glob("journal", "**/*.md"),
            clean=("journal-specs", "journal-plans", "journal-debug", "journal-epics"),
            stamp="`<!-- fr:journal-schema=N -->` header comment",
            read_stamp=_read_journal_stamp,
            write_version=_write_journal_stamp,
            validate=validate_journal,
            pinned_at=6,
            stamp_span=_journal_stamp_span,
        ),
        ArtifactKind(
            name="run",
            # 2: `StepRecord.answered_by` — gate provenance (spec
            # `2026-09-18-harness-parity-matrix-design` §3.D.2), migration
            # `fr.artifacts.run_provenance`.
            # 3: the accounting snapshot's four measured token fields — V2 telemetry
            # (spec `2026-09-20-bounded-executor-handoff-design` §5.C),
            # migration `fr.artifacts.run_telemetry`.
            # 4: `StepRecord.dispatch` — the dispatch-holder record (spec
            # `2026-09-20-dispatch-holder-identity-design` §4.A/§4.D),
            # migration `fr.artifacts.run_dispatch_holder`. It is 3 -> 4
            # rather than 2 -> 3 because gh#506's telemetry migration took
            # 3 first: two branches bumped the same kind in parallel, and a
            # kind has exactly one linear history, so the later one stacks.
            # All three are shape changes for the same reason: `RunState` is
            # `extra="forbid"`, so a cursor carrying the new keys RAISES for an
            # fr that predates them rather than ignoring them, whatever
            # "optional and defaulted" suggests. `RunState.schema_version`
            # exists so the stamp a migration writes stays readable.
            # 5: `StepRecord.units` — one record per unit (spec
            # `2026-09-20-unit-record-unification-design` §4.A/§4.F), migration
            # `fr.artifacts.run_unit_record`. The first run migration that
            # REWRITES A BODY, and the first change that REMOVES fields
            # (`items`, `dispatch`, top-level `accounting`) — which is why the
            # v1-v4 shape is frozen in `fr.run.legacy` and every hop of the
            # chain reads with that, never with the live model.
            # 6: `StepRecord.main_session` — main-session usage per step (spec
            # `2026-09-24-fr-goal-scope-proportion-cost-design` §D), migration
            # `fr.artifacts.run_main_session`. Additive, so stamp-only.
            # 7: `Attempt.estimate`, `Attempt.measured` and
            # `StepRecord.main_session` REMOVED — usage moved to its own kind
            # (spec `2026-09-25-lean-cost-aware-process-design` §5.B.4),
            # migration `fr.artifacts.run_usage_split`; the v5/v6 shape is
            # frozen as `fr.run.legacy.RunStateV6`.
            # 8: `RunState.driver` — who drives the run (gh#761), migration
            # `fr.artifacts.run_driver`. Additive, so stamp-only.
            # 9: `Attempt.tier` and `Attempt.bound` — the tier a subagent was
            # dispatched at and the model it resolved to (spec
            # `2026-10-06-cost-evidence-design` §D), migration
            # `fr.artifacts.run_bound_model`. Additive, so stamp-only.
            # 10: `RunState.fr_version` — the fr a run started under (spec
            # `2026-10-07-cloud-triage-design` §G, R16), migration
            # `fr.artifacts.run_fr_version`. Additive, so stamp-only.
            # 11: `RunState.issue` and `RunState.pr` — the run's issue and the
            # PR `fr pr create` opened (spec 2026-11-04-repo-feature-settings
            # R12, R14), migration `fr.artifacts.run_issue`. Additive, so stamp-only.
            # 12: `RunState.base_branch` — the explicit merge target, migration
            # `fr.artifacts.run_target`. Additive, so stamp-only.
            # 13: `Attempt.harness` may name `omp` (spec 2026-12-15-omp-harness R22), migration
            # `fr.artifacts.run_omp_harness`. The set the field validates against grew, which an
            # older fr reads as a validation error; the stamp makes it say "newer fr; upgrade".
            # 14: solo stops, handoffs and reshape history (`fr.artifacts.run_solo`).
            # 15: a held review's ticket records fix checks (`fix-check`, `fix-checked`, spec
            # 2026-12-batch-review-convergence R18), migration `fr.artifacts.run_fix_check`,
            # stamp only; the seal of a held ticket does not cover the stamp. `Ticket.journaled`
            # came with it: how far the review's journal went when it was issued.
            current_version=15,
            locator=repo_glob("run", "*.yaml"),
            clean=("run",),
            stamp="`schema_version` in the run yaml",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_run,
        ),
        ArtifactKind(
            name="matrix",
            # 1 -> 2 for `Row.verify` (spec
            # `2026-09-28-requirements-traceability-design` §H), migration
            # `fr.artifacts.matrix_verify`; `Matrix.schema_version` added with it.
            # 2 -> 3 for `Row.visual` (spec `2026-09-28-ui-visual-evidence-design`
            # §G), migration `fr.artifacts.matrix_visual`.
            # 3 -> 4: `Row.verify` names a strategy (`post-merge` becomes
            # `live`) and rows gain `scenario`/`issues`/`harnesses`/`walks`
            # (spec `2026-10-06-verification-strategies-design` §B), migration
            # `fr.artifacts.matrix_strategies`, every hop reading through the
            # frozen `fr.acceptance.legacy.MatrixV3`.
            # 4 -> 5: the status `skipped` splits into `unwired`/`walk-owed`/
            # `walked`/`manual` (spec `2026-10-11-debt-engine-design` §D),
            # migration `fr.artifacts.matrix_status_split`, every hop reading
            # through the frozen `fr.acceptance.legacy.MatrixV4`.
            # 5 -> 6 RETIRES the kind: the matrix is split into per-feature
            # fragments (the `acceptance-fragment` kind below) and deleted, with
            # its committed reports (spec `2026-11-04-repo-feature-settings-design`
            # R19), migration `fr.artifacts.matrix_fragments`, read through the
            # frozen `fr.acceptance.legacy.MatrixV5`. A matrix still on disk is stale.
            current_version=6,
            retired=True,
            locator=repo_glob("acceptance", "matrix.yaml"),
            stamp="`schema_version` in `matrix.yaml`",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_matrix,
        ),
        ArtifactKind(
            name="acceptance-fragment",
            # One feature's acceptance rows and amendments (spec
            # `2026-11-04-repo-feature-settings-design` R16, R19, §3.D), folded into
            # the effective matrix by `fr.acceptance.fold`. Born at 1; 1 -> 2 adds the
            # `local` status and its stamp (spec
            # `2026-11-14-acceptance-local-status-design` R7), migration
            # `fr.artifacts.fragment_local`, stamp only.
            # Its second home (spec `2026-12-12-fr-branch-layout` R5): under quiet and
            # stealth a merged feature's later amendments sit in `after-merge/acceptance.yaml`.
            current_version=2,
            locator=repo_glob("acceptance-fragment", "*.yaml"),
            clean=("acceptance-fragment",),
            stamp="`schema_version` in the fragment yaml",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_fragment,
            pinned_at=2,
            stamp_span=_yaml_stamp_span,
            viewed_as_itself=True,
        ),
        ArtifactKind(
            name="change-fragment",
            # A feature's release note below its root on the `fr` branch (spec
            # `2026-12-09-quiet-cutover` R54, R57): `bump` and `summary`, written by
            # `fr change add` and read by the `change-fragment` job and the release. Born
            # at 1, no migration; under `repo` the same two keys live in `.changes/` (not
            # an artifact), so nothing is registered there.
            current_version=1,
            locator=repo_glob("change", "*.yaml"),
            clean=("change",),
            stamp="`schema_version` in the fragment yaml",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_change,
        ),
        ArtifactKind(
            name="spec",
            # 1 -> 2: `## Requirements` is the `| ID | Requirement |` table (spec
            # `2026-11-26-spec-requirements-table-design` R4), migration
            # `fr.artifacts.spec_requirements_table` rewrites an `R<n>.` list.
            # 2 -> 3: `## Verification` declares `environments:` and a `gate:` line or a
            # Test Plan tag may name a gate instance (spec
            # `2026-11-29-tester-gate-walker-design`), migration
            # `fr.artifacts.spec_instances`, stamp only.
            # 3 -> 4: the gate `devops` is `ops-post` in a `gate:` line and a Test Plan tag
            # (spec `2026-12-09-gates-and-queue` R29b, R57), migration
            # `fr.artifacts.gate_names`, a text rewrite inside the file.
            current_version=4,
            locator=repo_glob("spec", "*.md"),
            clean=("spec",),
            stamp="`fr_schema:` in the front matter",
            read_stamp=_read_spec_stamp,
            write_version=_write_spec_stamp,
            validate=validate_spec,
            pinned_at=4,
            stamp_span=_spec_stamp_span,
            viewed_as_itself=True,
        ),
        ArtifactKind(
            name="epic",
            # A design that spans several features (spec
            # `2026-11-29-epics-architect-design` R1, R4). Born at 1. 2: the optional
            # `## Relationships` table (spec 2026-12-batch-epic-relationships R1), migration
            # `fr.artifacts.epic_relationships` — stamp-only.
            current_version=2,
            locator=repo_glob("epic", "*.md"),
            clean=("epic",),
            stamp="`fr_schema:` in the front matter",
            read_stamp=_read_epic_stamp,
            write_version=_write_epic_stamp,
            validate=validate_epic,
            viewed_as_itself=True,
        ),
        ArtifactKind(
            name="usage",
            # What a run cost, persisted beside its cursor (spec
            # `2026-09-25-lean-cost-aware-process-design` §5.B). Born at 1;
            # 1 -> 2 for `steps_by_role` and `units` (spec
            # `2026-10-06-cost-evidence-design` §C), stamp only; 2 -> 3 for a
            # session's `unpriced` reason (super-fr#2288), stamp only.
            current_version=3,
            locator=repo_glob("usage", "*.yaml"),
            clean=("usage",),
            stamp="`schema_version` in the usage yaml",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_usage,
            viewed_as_itself=True,
        ),
        ArtifactKind(
            name="followup",
            # A planless debug run's reviewed declaration. 2 adds `rows:` on a pre-merge op and
            # `rows_without_op:` (spec 2026-12-batch-premerge-ops-coverage), migration
            # `fr.artifacts.ops_rows`, stamp only. A run pins its text by digest, so the pin
            # reads it at version 1 (`pinned_at`) and a delivered run keeps its digest.
            current_version=2,
            locator=repo_glob("run", "*.followup.yml"),
            clean=("followup",),
            stamp="`schema_version` in the followup yaml",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_followup,
            viewed_as_itself=True,
            pinned_at=1,
            stamp_span=_yaml_stamp_span,
        ),
        ArtifactKind(
            name="tester-results",
            current_version=1,
            locator=repo_glob("run", "*.tester-results.yml"),
            clean=("tester-results",),
            stamp="`schema_version` in the tester results yaml",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_tester_results,
            viewed_as_itself=True,
        ),
        ArtifactKind(
            name="record",
            # One step's bookkeeping, as data (spec
            # `2026-09-25-lean-cost-aware-process-design` §5.C.1). Transient:
            # tracked while its step runs, deleted by the `fr run resolve
            # --record` that applies it. Born at 1; 1 -> 2 for `questions`
            # (spec `2026-09-26-dynamic-brainstorm-question-rounds-design`
            # §3.B), migration `fr.artifacts.record_questions`; 2 -> 3 for
            # `input`/`verify`/`unconfirmed` (spec
            # `2026-09-28-requirements-traceability-design` §H), migration
            # `fr.artifacts.record_input_unconfirmed`; 3 -> 4 for
            # `AcceptanceItem.visual`/`StepRecord.visual` (spec
            # `2026-09-28-ui-visual-evidence-design` §G), migration
            # `fr.artifacts.record_visual`; 4 -> 5 for `JournalItem.delegated`
            # (spec `2026-09-29-spec-fidelity-invention-design` §E), migration
            # `fr.artifacts.record_delegated`; 5 -> 6 for `StepRecord.shape`
            # (spec `2026-09-29-fr-goal-light-path-design` §A, the brainstorm
            # record's rebind onto `fr-goal-light`), migration
            # `fr.artifacts.record_shape`; 6 -> 7 REMOVES `JournalItem.delegated`
            # and the `unconfirmed` resolution (spec
            # `2026-09-29-spec-is-the-contract-design` §C), migration
            # `fr.artifacts.record_contract`, every hop reading through the
            # frozen `fr.record.legacy.RecordV6`; 7 -> 8 for
            # `AcceptanceItem.verify` naming a strategy and its `scenario`/
            # `issues`/`harnesses`/`walk` (spec
            # `2026-10-06-verification-strategies-design` §B), migration
            # `fr.artifacts.record_strategies`, read through the frozen
            # `fr.record.legacy.RecordV7`; 8 -> 9 because the acceptance status
            # `skipped` split (spec `2026-10-11-debt-engine-design` §D, R27),
            # migration `fr.artifacts.record_status_split`, read through the
            # frozen `fr.record.legacy.RecordV8`; 9 -> 10 for `JournalItem.gate`/
            # `narrows`/`filed_as` (spec `2026-10-14-exit-gates-design` §C, R10,
            # R12), migration
            # `fr.artifacts.record_exit_gates`, stamp only; 10 -> 11 for the
            # `acceptance:` section's amendment item (spec
            # `2026-11-04-repo-feature-settings-design` R16, R19, §5), migration
            # `fr.artifacts.record_amendments`, stamp only; 11 -> 12 for the
            # `lens` journal item (spec `2026-11-12-review-lenses-design` §3.B,
            # R4), migration `fr.artifacts.record_lens`, stamp only; 12 -> 13 for
            # the `answer-reopened-scope` round-2 trigger (spec
            # `2026-11-29-batch-ci-evidence-truth-design` R14, Design E), migration
            # `fr.artifacts.record_reopened`, stamp only. 13 -> 14: issued tickets
            # and input edits; no attempt inferred on migration. 14 -> 15 for
            # `JournalItem.same_as` (spec `2026-12-batch-review-convergence` R16),
            # migration `fr.artifacts.record_same_as`, stamp only. 15 -> 16: the debug
            # record's `followup` may carry `rows:` and `rows_without_op:` (spec
            # `2026-12-batch-premerge-ops-coverage`), migration `fr.artifacts.ops_rows`, stamp
            # only.
            current_version=16,
            locator=repo_glob("run", f"*{RECORDS_SUFFIX}/*.yaml"),
            clean=("records:*.yaml",),
            stamp="`schema_version` in the record yaml",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_record,
        ),
        ArtifactKind(
            name="profiles",
            # 1 -> 2: top-level `backend:`/`host:` become nested `forge:`, `ci:`
            # and `tracking:` blocks (spec `2026-09-28-fr-profiles-services-design`
            # §3.D), migration `fr.artifacts.profiles_services`. Fields MOVE, so
            # version 1 is read only through the frozen
            # `fr.services.legacy.ProfilesV1`. An unstamped file is version 1.
            # 2 -> 3 RELOCATES it to `.fr/profiles.yaml` in the configuration space
            # (spec 2026-11-19-event-driven-a-la-carte S1 R9, §D), writing
            # `schema_version: 3`, migration `fr.artifacts.config_migration`.
            current_version=3,
            locator=_moves.moved("profiles").new_locator,
            locators=(_moves.LEGACY_PROFILES, _moves.moved("profiles").new_locator),
            roots=_moves.moved_roots("profiles"),
            owns=_moves.moved_owns("profiles"),
            stamp="`schema_version` in the profiles yaml",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_profiles,
        ),
        *(
            # The files S1 moves into `.fr/` (R8, R9), stamped by their location: version
            # 1 at the old path, 2 at the new one. Born at 2; the 1 -> 2 hop relocates
            # (`fr.artifacts.config_migration`).
            ArtifactKind(
                name=kind,
                current_version=2,
                locator=_moves.moved(kind).new_locator,
                locators=(_moves.moved(kind).old, _moves.moved(kind).new_locator),
                roots=_moves.moved_roots(kind),
                owns=_moves.moved_owns(kind),
                stamp="its location (old path: 1, `.fr/`: 2)",
                read_stamp=location_stamp(_moves.moved(kind).old, _moves.moved(kind).new_locator),
                write_version=no_stamp_write,
                validate=validate,
            )
            for kind, validate in (
                ("workflow-config", validate_workflow_config),
                ("verification-config", validate_verification_config),
                ("models-config", validate_models_config),
                ("trackers-config", validate_trackers_config),
                ("plan-config", validate_plan_config),
                ("isolation-allow", validate_isolation_allow),
            )
        ),
        ArtifactKind(
            # Under quiet, the product checkout's own `.fr/` files (R11) move to
            # `fr-config`: version 1 in the product, 2 in the `fr-config` checkout.
            name="quiet-config",
            current_version=2,
            locator=_moves.rel("*"),
            locators=(_moves.rel("*"), _moves.rel("*")),
            roots=_moves.quiet_roots,
            owns=_moves.quiet_owns,
            stamp="its checkout (product: 1, `fr-config`: 2)",
            read_stamp=_moves.quiet_stamp,
            write_version=no_stamp_write,
            validate=validate_quiet_config,
        ),
        ArtifactKind(
            # The switch's settings file (R5, R6): the root `settings.yaml` on `fr`
            # (stealth: `<target-dir>/settings.yaml`) is 1 until the configuration branch
            # holds the same bytes at `.fr/settings.yaml`, then it is R6's legacy copy.
            name="settings-location",
            current_version=2,
            locator=_moves.rel(_moves.SETTINGS),
            locators=(_moves.SETTINGS, _moves.rel(_moves.SETTINGS)),
            roots=_moves.settings_roots,
            stamp="the configuration branch holding it (old switch only: 1)",
            read_stamp=_moves.settings_stamp,
            write_version=no_stamp_write,
            validate=validate_settings_location,
        ),
        ArtifactKind(
            name="ops",
            # A plan's manual operations, canonical carrier (spec
            # `2026-10-22-fr-ops-design` R1, R2, R17). Born at 1; 2 adds the
            # `none:` acknowledgement (spec 2026-11-01-ops-gate-probes R4, stamp only).
            # 3 adds `env:` on a post-merge op (spec 2026-11-29-tester-gate-walker R2),
            # migration `fr.artifacts.ops_env`, stamp only. 4 adds `rows:` on a pre-merge op
            # and `rows_without_op:` (spec 2026-12-batch-premerge-ops-coverage R1, R5),
            # migration `fr.artifacts.ops_rows`, stamp only.
            current_version=4,
            locator=repo_glob("plan", "*/ops.yaml"),
            clean=("plan:ops.yaml",),
            stamp="`schema_version` in `ops.yaml`",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_ops,
            pinned_at=3,
            stamp_span=_yaml_stamp_span,
        ),
        ArtifactKind(
            name="probes",
            # A plan's tester probes (spec `2026-11-29-tester-gate-walker-design` R18).
            # Born at 1, so it needs no migration.
            current_version=1,
            locator=repo_glob("plan", "*/probes.yaml"),
            clean=("plan:probes.yaml",),
            stamp="`schema_version` in `probes.yaml`",
            read_stamp=_read_yaml_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_probes,
        ),
        ArtifactKind(
            name="agents",
            # The repo's own copy of fr's two dispatched agents, so a Claude Code
            # cloud session can dispatch them from its first turn (spec
            # `2026-10-07-cloud-triage-design` §H, R19). Born at 1. A release that
            # changes either canonical agent moves this AND registers
            # `fr.artifacts.agents_kind.rerender_migration` for the hop
            # (`tests/unit/test_tripwire_agents_data.py` pins the pair).
            # 2: fr-spec-reviewer checks the `## Test Plan` heading (#1315).
            # 3: fr-spec-reviewer reviews against the repo's settings (repo-feature-settings R15).
            # 4: fr-phase-executor pushes with `fr push` (repo-feature-settings R12).
            # 5: both agents say a lens can be added or suggested (review-lenses R14).
            # 6: fr-phase-executor runs the fast tier last under a declared `tests: ci`
            #    (2026-11-19-local-suite-cost R8).
            # 7: fr-spec-reviewer checks the spec's `## Design shape` (show-me-visuals R13).
            # 8: fr-spec-reviewer ends its return with a `review-findings` block of its
            #    `s<k>` ids (2026-11-29-batch-ci-evidence-truth R10).
            # 9: fr-spec-reviewer flags post-merge operator prose (post-merge-steps R6).
            # 10: fr-spec-reviewer reads the spec journal and the records directory
            #     through `fr settings paths --shell`, not `docs/fr/` literals
            #     (2026-12-03-metadata-off-product-branch R19).
            # 11: fr-phase-executor says what omp does in each harness clause
            #     (2026-12-15-omp-harness R20).
            # 12: both agents name the shipped `docs-accuracy` lens
            #     (2026-12-docs-placement-accuracy R13).
            # 13: fr-phase-executor runs a suite in a form that keeps its exit status (#1942).
            # 14: fr-spec-reviewer sends a driver state import to `ops.yaml` (#2254).
            current_version=14,
            locator=".claude/agents/fr-*.md",
            stamp=f"`{AGENTS_STAMP_KEY}` in the agent's front matter",
            read_stamp=_read_agents_stamp,
            write_version=_write_agents_stamp,
            validate=validate_agents,
            owns=_is_shipped_agent,
        ),
        ArtifactKind(
            name="gate-pass",
            # A merged feature's gate passes, in its `after-merge/` on the placement branch
            # (spec `2026-12-03-metadata-off-product-branch-design` R7): each `fr gate
            # pass` under quiet appends `{gate, walks, tracker, at, pr}`. Evidence only:
            # the forge label stays the gate ledger. 1 -> 2 adds `skips:`, the recorded
            # skips of the landing order of post-merge ops (spec 2026-12-09-gates-and-queue
            # R29d), migration `fr.artifacts.gate_pass_skips`, stamp only.
            current_version=2,
            locator=f"{FEATURES_DIR}/*/*/after-merge/gate-passes.yaml",
            roots=_nowhere,
            clean=("gate-passes",),
            stamp="`schema_version` in the gate-passes yaml (a file with no `skips:` is current)",
            read_stamp=_read_gate_pass_stamp,
            write_version=_write_yaml_stamp,
            validate=validate_gate_pass,
        ),
        ArtifactKind(
            name="feature",
            # A feature's own record in the clean layout of the placement branch
            # (spec `2026-12-12-fr-branch-layout` R4): `feature.yaml` holds its branch, the
            # product commit it stood on and the heads fr pushed, in place of `OWNER`, `BASE`
            # and `HEADS`. Born at 1, so it owes no migration.
            current_version=1,
            locator=f"{FEATURES_DIR}/*/*/feature.yaml",
            roots=_nowhere,
            clean=("feature",),
            stamp="`fr_schema` in `feature.yaml`",
            read_stamp=_read_feature_stamp,
            write_version=_write_feature_stamp,
            validate=validate_feature,
        ),
        ArtifactKind(
            name="consumer-pipeline",
            # A consumer repo's acceptance pipeline, scaffolded by `fr acceptance init`
            # (spec `2026-12-02-consumer-ci-pin-design` R2, R3). Born at 2: version 1 is
            # the pre-pin era (an `@main` install or a shallow checkout), recognised
            # from content, and the 1 -> 2 hop pins the install and adds full history
            # (`fr.artifacts.consumer_pipeline`). The stamp is the content, so writing
            # it only re-reads the file.
            current_version=2,
            locator=_consumer_pipeline_paths()[-1],
            locators=_consumer_pipeline_paths(),
            roots=lambda root, _i: [root],
            stamp="the pipeline's content: a pinned fr install line and full history",
            read_stamp=_read_consumer_pipeline_stamp,
            write_version=_verify_consumer_pipeline_stamp,
            validate=validate_consumer_pipeline,
            owns=_is_consumer_pipeline,
        ),
    )
}


def artifact_kind(name: str) -> ArtifactKind:
    """The registered kind called `name`. Raises `UnknownArtifactKindError`."""
    try:
        return ARTIFACT_KINDS[name]
    except KeyError:
        raise UnknownArtifactKindError(
            f"unknown artifact kind {name!r} (known: {', '.join(sorted(ARTIFACT_KINDS))})"
        ) from None


def as_pinned(layout_kind: str, name: str, text: str) -> str:
    """*text*, the file called *name* of the layout kind *layout_kind* (`ArtifactKind.clean`),
    as a run ticket pins it: its stamp at `ArtifactKind.pinned_at`, nothing else changed. A
    file with no stamp, and one no such kind stamps, come back as they are."""
    for kind in ARTIFACT_KINDS.values():
        if kind.pinned_at is None or kind.stamp_span is None:
            continue
        if layout_kind not in kind.clean and f"{layout_kind}:{name}" not in kind.clean:
            continue
        bom = len(_BOM) if text.startswith(_BOM) else 0
        span = kind.stamp_span(text[bom:])
        if span is not None:
            return f"{text[: bom + span[0]]}{kind.pinned_at}{text[bom + span[1] :]}"
    return text


def iter_paths_of(repo_root: Path, kind: ArtifactKind) -> Iterator[Path]:
    """Every live artifact of `kind` under `repo_root`, sorted.

    Archived artifacts are never yielded — the locators cannot reach
    `implemented/`, and this re-checks so a future locator edit cannot quietly
    start rewriting shipped history. The one repair that does reach the
    archive (`drop-vk-version`) declares it in `Repair.extra_locators` and is
    walked by the runner's `_scan_extra`, never through here.

    Takes the kind rather than its name so the migration runner can walk the
    kinds it was handed without re-entering the global mapping (the runner's
    registry is injectable in tests); `iter_artifact_paths` is the by-name
    front door and the archive check lives here, once, for both.
    """
    # A locator below the artifact root also globs the same pattern below the OLD root
    # (spec 2026-12-09-quiet-cutover R48): a tree not yet renamed is planned, and its stale
    # stamps are reported, before `fr migrate artifacts --yes` moves it.
    from fr.artifacts.paths import outside_repo, to_old_root

    if (kind.clean or placement_bound(kind.locator)) and outside_repo(repo_root) is not None:
        yield from _on_the_placement(repo_root, kind)
        return
    seen: set[Path] = set()
    for index, locator in enumerate(kind.all_locators):
        roots = kind.roots(repo_root, index) if kind.roots is not None else [Path(repo_root)]
        old = to_old_root(locator)
        patterns = (locator,) if old is None else (locator, old)
        for root, pattern in ((r, p) for r in roots for p in patterns):
            for path in sorted(root.glob(pattern)):
                if path in seen or ARCHIVE_SEGMENT in path.relative_to(root).parts:
                    continue
                if kind.owns is not None and not kind.owns(path):
                    continue
                if path.is_file():
                    seen.add(path)
                    yield path


def _on_the_placement(repo_root: Path, kind: ArtifactKind) -> Iterator[Path]:
    """Every artifact of *kind* on the placement branch, as a reader of it sees it. A feature
    that is closed out is history, as the archive is under `repo`: only what says whose it is
    and what was recorded after its merge are still read (spec 2026-12-09-epics-off-repo R13).
    A path that goes through a link below the root is no artifact: others push that branch, and
    a migration would write wherever the link leads (`placement_links` names them, gh#2027)."""
    from fr.artifacts.clean_layout import globs_of  # lazy: it needs fr.settings, which needs this
    from fr.artifacts.layout import layout_for

    layout = layout_for(repo_root, read_only=True)
    done = {f.id for f in layout.features() if closed_out(f.records)}
    seen: set[Path] = set()
    linked: dict[Path, bool] = {layout.root: False}

    def through_a_link(path: Path) -> bool:
        if path not in linked:
            linked[path] = through_a_link(path.parent) or path.is_symlink()
        return linked[path]

    for named in kind.clean:
        view_kind, _, inside = named.partition(":")
        for pattern in globs_of(view_kind):
            for path in sorted(layout.root.glob(f"{pattern}/{inside}".rstrip("/"))):
                home = layout.home_of(path)
                frozen = home is not None and home.feature in done and not home.after_merge
                if path in seen or (frozen and view_kind != "feature") or not path.is_file():
                    continue
                if through_a_link(path):
                    continue
                seen.add(path)
                yield path


def placement_links(repo_root: Path, *, own: bool = False) -> list[Path]:
    """Every link on the placement branch, by path, or with *own* those in the checkout's own
    feature alone (for what runs before every command); none under `repo`, whose checkout may
    hold links of its own. fr writes no link there, so each is somebody else's."""
    from fr.artifacts.clean_layout import CleanLayout
    from fr.artifacts.layout import layout_for
    from fr.artifacts.paths import outside_repo

    if outside_repo(repo_root) is None:
        return []
    layout = layout_for(repo_root, read_only=True)
    if not isinstance(layout, CleanLayout) or (own and layout.own is None):
        return []
    return layout.links(layout.own if own else None)


def _merged(space: ArtifactSpace, repo_root: Path) -> bool:
    """Whether the feature *space* names has merged to the default ref (`merged_features`).
    A default ref git cannot read judges nothing merged: the root stays the caller's own. A
    linked merge record, of any feature, is refused by name: what runs after the migration gate
    reads the records of every feature, and relies on that (gh#2027)."""
    from fr.placement.merged import merged_features

    return (
        space.feature is not None
        and merged_features(space, repo_root).get(space.feature) is not None
    )


def own_feature(repo_root: Path) -> Callable[[Path], bool]:
    """Whether an artifact path is this checkout's to MIGRATE. Under quiet only its own
    feature (the one whose `feature.yaml` names its branch) is: another feature's root
    belongs to another branch's workspace, which may be editing it, and R23 ties each
    commit's one feature path to the branch making it. Its stale artifacts are reported
    and migrated when that workspace next runs fr. Validation still reads every root.
    Its own root counts only while that feature has not merged: a merged root is frozen
    (spec 2026-12-09-quiet-cutover R27), so it is reported like another's. Everything is
    this checkout's under `repo`. A detached checkout with no `fr` worktree
    (a forge's CI, spec 2026-12-03-metadata-off-product-branch R24, review p7-r1) is
    read through `read_space`: its feature-less snapshot holds no feature of its own, so
    only the repo configuration in the product checkout is migrated there, and the gate
    neither refuses nor makes a worktree. The epic root is no checkout's own (spec
    2026-12-09-epics-off-repo R14): every writer shares it, so only `fr migrate artifacts`
    migrates it, committing through `fr.epic.root.commit_epic`."""
    from fr.artifacts.layout import layout_of
    from fr.artifacts.paths import LEGACY_SWITCH_SETTINGS, REPO, read_space

    space = read_space(repo_root)
    if space.placement == REPO:
        return lambda _path: True
    top = space.root.resolve()
    # The old settings copy is the repository's configuration, which its migration carries to
    # the configuration branch: whatever the placement branch's layout, and changing nothing
    # on that branch (spec 2026-11-28-s1-followups R4).
    switch = top / LEGACY_SWITCH_SETTINGS
    if space.refused is not None:  # a branch in the old layout: only its conversion writes it
        return lambda path: path.resolve() == switch or not path.resolve().is_relative_to(top)
    layout = layout_of(space, repo_root)
    mine = layout.emitted("").resolve() if space.feature is not None else None
    if mine is not None and _merged(space, repo_root):
        mine = None  # a merged root is frozen, the caller's own too (spec 2026-12-09 R27)

    def owned(path: Path) -> bool:
        resolved = path.resolve()
        if path.is_relative_to(space.root) and not resolved.is_relative_to(top):
            return False  # a link on the placement branch that leads out of it (gh#2027)
        if resolved == switch or not resolved.is_relative_to(top):
            return True  # the repository's configuration
        return mine is not None and resolved.is_relative_to(mine)

    return owned


def iter_artifact_paths(repo_root: Path, name: str) -> Iterator[Path]:
    """Every live artifact of kind `name` under `repo_root`, sorted."""
    yield from iter_paths_of(repo_root, artifact_kind(name))


def iter_all_artifacts(repo_root: Path) -> Iterator[tuple[ArtifactKind, Path]]:
    """`(kind, path)` for every live artifact of every registered kind."""
    for name, kind in ARTIFACT_KINDS.items():
        for path in iter_artifact_paths(repo_root, name):
            yield kind, path


def read_version(name: str, path: Path) -> int:
    """The version `path` declares — `PRE_FRAMEWORK_VERSION` when unstamped."""
    return artifact_kind(name).read_version(path)


def write_version(name: str, path: Path, version: int) -> None:
    """Stamp `path` with `version`, disturbing nothing else in the file."""
    artifact_kind(name).write_version(path, version)
