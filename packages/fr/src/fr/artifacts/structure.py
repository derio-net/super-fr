"""Per-kind structure validators — what `fr validate artifacts` checks (spec §3.F).

One function per artifact kind, each `(path) -> list[str]` of human-readable
problems ("" is never a problem; an empty list means valid). They are attached
to their kind in `fr.artifacts.registry`, so the registry stays the ONE place
that enumerates kinds and a new kind cannot appear here without appearing there.

Three rules the functions obey:

1. **Name the field.** "invalid" without a field name is a validator nobody
   uses. Every message either names the missing/invalid field or quotes the
   offending line with its number.
2. **Reuse the canonical schema.** The closed-world kinds already have a
   pydantic model (`PlanMeta`, `RunState`, `Matrix`) and the open ones a
   parser (`parse_journal`, `fr.parser.parse`); validation goes through those
   rather than growing a second definition of "valid" that can drift.
3. **Read only.** These run against files an operator has open. Nothing here
   writes, and nothing re-serialises.

The YAML kinds are parsed with `fr.yamlio.StrictLoader`, not `yaml.safe_load`: a
duplicate key is the one corruption a schema check cannot see, because PyYAML
resolves it before the model ever runs (see that class's docstring).

Imports of the heavier `fr` modules are deliberately *inside* the functions:
`fr.artifacts.registry` is imported at CLI entry by the migration trigger,
before every command, and must not drag the plan parser and pydantic models in
with it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from fr.artifacts.clean_index import AFTER, LEGACY_FILE
from fr.forge_body import escape_hidden
from fr.yamlio import StrictLoader

if TYPE_CHECKING:  # pragma: no cover — typing only, keeps the runtime
    # import of `fr.run.model` inside the function that needs it (see the
    # module docstring's note on CLI-entry import cost).
    from fr.run.model import RunState

# --- shared helpers ------------------------------------------------------


def _load_mapping(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    """`(mapping, problems)` — a non-mapping, unparseable, or duplicate-keyed
    file is a problem."""
    try:
        data: Any = yaml.load(path.read_text(), Loader=StrictLoader)  # noqa: S506
    except yaml.YAMLError as e:
        return None, [f"not valid YAML: {e}"]
    if data is None:
        return None, ["file is empty"]
    if not isinstance(data, dict):
        return None, [f"top level must be a mapping, got {type(data).__name__}"]
    return data, []


def _loc(parts: tuple[Any, ...]) -> str:
    """A pydantic error location as a field path: `rows[3].status`."""
    out = ""
    for part in parts:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out or "<root>"


def _model_problems(model: Any, data: dict[str, Any]) -> list[str]:
    """Validate `data` against a pydantic model, one message per error."""
    from pydantic import ValidationError

    try:
        model.model_validate(data)
    except ValidationError as e:
        problems = []
        for err in e.errors():
            field = _loc(tuple(err["loc"]))
            if err["type"] == "missing":
                problems.append(f"missing required field `{field}`")
            else:
                problems.append(f"invalid field `{field}`: {err['msg']}")
        return problems
    return []


# --- plan ----------------------------------------------------------------


_PHASE_FILE_RE = re.compile(r"^\d{2}\.yaml$")


def validate_plan(path: Path) -> list[str]:
    """`_meta.yaml` against `PlanMeta`, every `NN.yaml` strict-loaded, then the
    whole folder through the parser.

    The folder parse is what catches a malformed `NN.yaml`, and it passes
    `enforce_fr_version=False`: a ceiling that excludes this fr is a *migration*
    question (the stamp check and `fr migrate artifacts` own it), not a
    structural one, and reporting it twice in different words helps nobody.

    **Every YAML file in the folder gets the strict loader, not just
    `_meta.yaml`** (review r5-c4). A plan is a FOLDER of YAML carriers and the
    interesting one is `NN.yaml`: tick state lives there, so a `01.yaml`
    declaring `state:` twice loses whichever block PyYAML drops — silently
    un-ticking steps an agent had completed — and `parse()` uses
    `yaml.safe_load`, which keeps the last occurrence and says nothing. Before
    this, `.claude/rules/artifact-versioning.md`'s "a duplicate YAML key in any
    of the three YAML-carried kinds fails `fr validate artifacts`" was true of
    a plan's `_meta.yaml` and false of the file that actually carries its state.
    """
    from fr.parser import PlanSchemaError, parse
    from fr.types import PlanMeta

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    problems = _model_problems(PlanMeta, data)
    if problems:
        return problems
    for phase_file in sorted(path.parent.iterdir()):
        if not phase_file.is_file() or not _PHASE_FILE_RE.match(phase_file.name):
            continue
        _, phase_problems = _load_mapping(phase_file)
        problems.extend(f"{phase_file.name}: {p}" for p in phase_problems)
    if problems:
        return problems
    try:
        # structure only: no settings are read, so no product checkout is owed (p8-r7)
        parse(path.parent, enforce_fr_version=False, say_unnamed=False)
    except PlanSchemaError as e:
        return [f"plan folder does not parse: {e}"]
    return []


# --- journal -------------------------------------------------------------


def validate_journal(path: Path) -> list[str]:
    """Every entry parses, and no entry id appears twice.

    `fr journal add` refuses duplicate `--id` values, so two entries sharing one id can
    only come from a hand edit or a bad splice — and `fr journal render
    --entry` would then silently show the first.
    """
    from fr.journal.model import JournalParseError, parse_journal

    try:
        entries = parse_journal(path.read_text())
    except JournalParseError as e:
        return [str(e)]

    from fr.artifacts.registry import _read_journal_stamp
    from fr.journal.model import is_epic_material, owed_key

    problems: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        if entry.id in seen:
            problems.append(f"duplicate journal entry id `{entry.id}` — the entry appears twice")
        seen.add(entry.id)
    owed = [e for e in entries if e.kind == "owed"]
    for entry in owed:
        if owed_key(entry) is None:
            problems.append(
                f"owed entry `{entry.id}` has no well-formed `owed_key:` line — every owed "
                "item carries exactly one key (spec:<slug>#step<n>, plan:<name>#p<n>, row:<id>)"
            )
    try:
        version: int | None = _read_journal_stamp(path) or 1
    except Exception:  # noqa: BLE001 — the stamp check reports an unreadable stamp
        version = None
    for kind, needs in (("owed", 2), ("op", 3), ("lens", 4)):
        ids = [e.id for e in entries if e.kind == kind]
        if ids and version is not None and version < needs:
            problems.append(
                f"carries `{kind}` entr(ies) {', '.join(ids)} but is stamped "
                f"journal schema {version} — the `{kind}` kind needs schema {needs}"
            )
    epic = [e.id for e in entries if is_epic_material(e)]
    if epic and version is not None and version < 5:
        problems.append(
            f"carries epic-scope or `supersedes`/`imported` entr(ies) {', '.join(epic)} but is "
            f"stamped journal schema {version} — they need schema 5"
        )
    linked = [e.id for e in entries if e.same_as is not None]
    if linked and version is not None and version < 7:
        problems.append(
            f"carries `same-as` on {', '.join(linked)} but is stamped journal schema {version} "
            "— it needs schema 7"
        )
    from fr.artifacts.journal_op_binding import is_bound

    bound = [e.id for e in entries if e.kind == "op" and is_bound(e.body)]
    if bound and version is not None and version < 8:
        problems.append(
            f"carries `head`, `text`, `harness` or `model` on op entr(ies) {', '.join(bound)} "
            f"but is stamped journal schema {version} — they need schema 8"
        )
    from fr.artifacts.gate_names import JOURNAL_VERSION, OLD_NAMES, old_journal_gates

    if version is not None and version >= JOURNAL_VERSION:
        if old := old_journal_gates(path.read_text()):
            problems.append(
                f"entr(ies) {', '.join(old)} write the gate {OLD_NAMES}, which is `ops-post` from "
                f"journal schema {JOURNAL_VERSION} (gates-and-queue R29b)"
            )
    return problems


# --- ops -----------------------------------------------------------------


OPS_NONE_VERSION = 2
OPS_ENV_VERSION = 3
"""The `ops` kind version that introduced `none:` (spec 2026-11-01-ops-gate-probes R4)."""
OPS_ROWS_VERSION = 4
"""The `ops` kind version that introduced `rows:` and `rows_without_op:` (spec
2026-12-batch-premerge-ops-coverage R1, R5)."""


def validate_ops(path: Path) -> list[str]:
    """A plan's `ops.yaml` (spec `2026-10-22-fr-ops-design` R1, R17) against
    `OpsFile`: every op parses as an `Op`, and no op id appears twice. A `none:`
    acknowledgement needs a version-2 stamp (spec 2026-11-01-ops-gate-probes R4): no fr
    that wrote version 1 knew the key."""
    from fr.artifacts.ops_env import carries_env
    from fr.artifacts.ops_rows import rows_keys
    from fr.ops.model import OpsFile

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    stamp = data.get("schema_version", 1)
    if "none" in data and not (isinstance(stamp, int) and stamp >= OPS_NONE_VERSION):
        return [f"`none:` needs `schema_version: {OPS_NONE_VERSION}` or later (stamped {stamp})"]
    if carries_env(data) and not (isinstance(stamp, int) and stamp >= OPS_ENV_VERSION):
        return [
            f"an op's `env:` needs `schema_version: {OPS_ENV_VERSION}` or later (stamped {stamp})"
        ]
    if not (isinstance(stamp, int) and stamp >= OPS_ROWS_VERSION):
        if keys := rows_keys(data):
            return [
                f"`{k}:` needs `schema_version: {OPS_ROWS_VERSION}` or later (stamped {stamp})"
                for k in keys
            ]
    problems = _model_problems(OpsFile, data)
    if problems:
        return problems
    seen: set[str] = set()
    for op in OpsFile.model_validate(data).ops:
        if op.id in seen:
            problems.append(f"op `{op.id}` is defined twice")
        seen.add(op.id)
    return problems


def validate_probes(path: Path) -> list[str]:
    """A plan's `probes.yaml` (spec `2026-11-29-tester-gate-walker-design` R18) against
    `ProbesFile`: each probe has a `run`, or a `snapshot` and `compare` pair, or all three;
    no unknown key; no id twice."""
    from fr.tester.probes_model import ProbesFile

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    return _model_problems(ProbesFile, data)


# --- run -----------------------------------------------------------------


def validate_run(path: Path) -> list[str]:
    """`RunState`, plus the cross-references the model does not encode.

    Each is a relationship between fields rather than a field, so the schema
    cannot see it:

    1. the cursor must name a step the run actually records;
    2. a cursor carrying `units` must DECLARE at least the version that map
       appeared in. A v5 body under an older stamp is the one state nothing
       else would catch — it is what the 4 -> 5 migration's crash window
       leaves behind, and any fr that believed the stamp would raise on the
       key;
    3. the unit-key grammar and the state rule of spec
       `2026-09-20-unit-record-unification-design.md` §4.B
       (`_run_unit_problems`).

    What is NOT here any more, on purpose: the partial-measurement check. A
    measurement is `MeasuredTokens`, whose four figures are all required, so a
    partial one cannot be represented and `RunState` itself refuses it — the
    invariant became structural (§4.A) and the check disappeared rather than
    moving. A v4 file carrying one never reaches this function in the v5
    shape: the migration refuses it and leaves it byte-identical.
    """
    from fr.run.model import UNIT_RECORD_SCHEMA_VERSION, RunState

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    problems = _model_problems(RunState, data)
    if problems:
        return problems

    state = RunState.model_validate(data)
    if state.cursor not in state.steps:
        known = ", ".join(state.steps) or "none"
        problems.append(
            f"`cursor` names `{state.cursor}`, which is not a recorded step (recorded: {known})"
        )
    carries_units = any(record.units for record in state.steps.values())
    if carries_units and state.schema_version < UNIT_RECORD_SCHEMA_VERSION:
        problems.append(
            f"a step carries `units` but `schema_version` is {state.schema_version}; that "
            f"map appeared in version {UNIT_RECORD_SCHEMA_VERSION}, so this file declares a "
            "shape it does not have — `fr migrate artifacts --yes` finishes the job"
        )
    problems.extend(_run_unit_problems(state))
    return problems


_GROUPED_UNIT_KEY_RE = re.compile(r"^phase/\d+/.+$")
_PHASE_UNIT_KEY_RE = re.compile(r"^phase/\d+$")
_STEP_UNIT_KEY_RE = re.compile(r"^step/.+$")
"""The three unit-key forms of spec §4.B: `phase/<n>/<member-id>` for a grouped
`for_each` member, `phase/<n>` for an ungrouped phase or manual marker, and
`step/<step-id>` for a flat non-iterating step.

The `step/` namespace is load-bearing rather than decorative: a repo-authored
step id may itself contain a `/` — `fr.workflow.check.check_workflow` checks
duplicate ids, dangling `needs`, cycles and unknown capabilities, and
constrains no characters at all — so without the prefix the key spaces are
not provably disjoint."""


def _run_unit_problems(state: RunState) -> list[str]:
    """The invariants `StepRecord.units` states but pydantic cannot (§4.B).

    These live here rather than on the model deliberately. `advance`, `claim`,
    `resolve` and `adopt` build every key and record themselves, so a
    violation only reaches a file by hand-edit or a bad merge — the threat
    model `.claude/rules/artifact-versioning.md` names for a git-tracked,
    hand-editable artifact. Refusing them in `parse_run_state` would make a
    damaged cursor unreadable by the very commands an operator needs in order
    to repair it; reporting them from `fr validate artifacts` is what makes
    the damage visible without making it unrecoverable.

    **`phase/<n>` is broader than the spec's first wording.** §4.B called it
    "gh#496's manual-phase marker — `state: manual`, always". A captured
    cursor refutes the "always": a flat `for_each: phase` step (no member
    steps) records its phases under the same key with an ordinary state
    (`tests/fixtures/run_cursors/v1/2026-09-09-feat-issue-464.yaml`,
    `phase/1: pending`), and `fr run adopt` still writes that. Enforcing
    `manual` would have made every such cursor fail validation the moment it
    migrated. A workflow with schema 2 dispatches the flat phase itself;
    a manual marker still never holds an attempt.
    """
    from fr.run.model import workflow_schema

    problems: list[str] = []
    for step_id, record in state.steps.items():
        for key, unit in (record.units or {}).items():
            where = f"step `{step_id}` unit `{key}`"
            attempts = unit.attempts
            if _STEP_UNIT_KEY_RE.match(key):
                if unit.state is not None:
                    problems.append(
                        f"{where} carries `state: {unit.state}`; a flat step's unit has no "
                        "state of its own — the step's `state` is that fact's one home, and "
                        "a fact with two homes drifts"
                    )
                if not attempts and not unit.evidence:
                    problems.append(
                        f"{where} records nothing — no attempts and no evidence; a unit key "
                        "with no history means nothing"
                    )
            elif _GROUPED_UNIT_KEY_RE.match(key):
                if unit.state is None:
                    problems.append(
                        f"{where} carries no `state`; a grouped member's state has no other "
                        "home, so `advance` can neither dispatch nor skip it"
                    )
            elif _PHASE_UNIT_KEY_RE.match(key):
                if unit.state is None:
                    problems.append(f"{where} carries no `state`")
                if attempts and (
                    workflow_schema(state) != 2 or unit.state == "manual" or record.members
                ):
                    problems.append(
                        f"{where} records {len(attempts)} attempts; only a schema-2 flat phase "
                        "may carry attempts, never a manual marker or a grouped phase"
                    )
            else:
                problems.append(
                    f"{where} is not a unit key — expected `step/<step-id>` for a flat "
                    "agent step, `phase/<n>/<member-id>` for a grouped one, or `phase/<n>`"
                )
            synthesized_at = [i for i, a in enumerate(attempts) if a.synthesized]
            if synthesized_at and synthesized_at != [0]:
                problems.append(
                    f"{where} has a synthesized attempt at position "
                    f"{', '.join(str(i + 1) for i in synthesized_at)}; the 4 -> 5 migration "
                    "writes at most one, and FIRST — nothing precedes a dispatch that predates "
                    "the dispatch record"
                )
            # A synthesized attempt carries a migrated cost, never a hold, so it
            # is not "open" however long it goes without a `returned`.
            open_at = [
                i for i, a in enumerate(attempts) if a.returned is None and not a.synthesized
            ]
            if len(open_at) > 1:
                problems.append(
                    f"{where} has {len(open_at)} open attempts; at most one unit may be "
                    "held at a time, or two writers share one worktree"
                )
            elif open_at and open_at[0] != len(attempts) - 1:
                problems.append(
                    f"{where} leaves attempt {open_at[0] + 1} of {len(attempts)} open while a "
                    "later one is closed; the open attempt is the LAST one, and every "
                    "reader takes it from the end"
                )
    return problems


# --- matrix --------------------------------------------------------------


def validate_matrix(path: Path) -> list[str]:
    """The acceptance matrix against `Matrix`.

    Ref resolution and staleness are `fr acceptance check`'s job and stay
    there; this is the shape only, so the two gates cannot disagree.
    """
    from fr.acceptance.model import Matrix

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    problems = _model_problems(Matrix, data)
    if problems:
        return problems
    return _matrix_strategy_problems(Matrix.model_validate(data), path.parents[2])


def validate_fragment(path: Path) -> list[str]:
    """One acceptance fragment against `Fragment` (spec 2026-11-04-repo-feature-settings
    R19), plus what only the folder can show: every fragment names the same `repo:`.

    Whether the fragments FOLD (a row defined twice, an amendment on an unknown row)
    needs git history and is `fr.acceptance.fold`'s answer."""
    from fr.acceptance.fragment import Fragment, parse_fragment, source_of
    from fr.acceptance.model import AcceptanceError

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    problems = _model_problems(Fragment, data)
    if problems:
        return problems
    try:
        fragment = parse_fragment(path.read_text(), source=source_of(path))
    except AcceptanceError as e:
        return [str(e)]
    if AFTER in path.parts and fragment.rows:
        # what is recorded after a merge amends the feature's frozen rows and defines none
        problems.append(
            f"{AFTER}/{path.name}: what is recorded after a merge holds amendments only, no rows "
            f"({', '.join(r.id for r in fragment.rows)})"
        )
    problems += _another_feature(path, fragment.feature)
    for sibling, theirs in _fragment_repos(_fragments_beside(path)):
        if sibling == path:
            continue
        if isinstance(theirs, str) and theirs != fragment.repo:
            problems.append(
                f"`repo: {fragment.repo}` disagrees with {sibling.name} (`repo: {theirs}`): "
                "every fragment names the same repo"
            )
    problems += _local_stamp_problems(fragment)
    return problems + _matrix_strategy_problems(fragment, path.parents[3])


def _another_feature(path: Path, named: str) -> list[str]:
    """A fragment in a feature's directory names that feature. One that had other ids before a
    conversion keeps what its fragment said, and the fold judges it."""
    from fr.artifacts.clean_layout import feature_at
    from fr.artifacts.layout import FEATURE_FILE

    top = path.parent.parent if path.parent.name == AFTER else path.parent
    found = feature_at(top)
    if found is None or named == found[1]:
        return []
    claim, _ = _load_mapping(top / FEATURE_FILE) if (top / FEATURE_FILE).is_file() else ({}, [])
    if (claim or {}).get("formerly"):
        return []
    return [f"{path.name}: `feature: {named}` is in the directory of {found[1]}"]


def validate_change(path: Path) -> list[str]:
    """A feature's change fragment (spec 2026-12-09-quiet-cutover R54, R57): exactly `bump` and
    `summary` (one line) and an optional `schema_version: 1`."""
    from fr.change.model import ChangeError, parse

    problems: list[str] = []
    try:
        parse(path.read_text(), path.name)
    except ChangeError as e:
        problems.append(str(e))
    except OSError, UnicodeDecodeError:
        problems.append("file cannot be read")
    return problems


def validate_feature(path: Path) -> list[str]:
    """A feature's `feature.yaml` (spec 2026-12-12-fr-branch-layout R4) against its
    closed-world model (`fr.artifacts.feature_kind`): every branch, commit and path judged,
    no repeated key, and the file in a feature's own directory."""
    from fr.artifacts.clean_layout import location_problems
    from fr.artifacts.feature_kind import problems_of

    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return [f"cannot be read as text: {e}"]
    return [*location_problems(path), *problems_of(text)[1]]


def validate_gate_pass(path: Path) -> list[str]:
    """A feature's `after-merge/gate-passes.yaml` (spec
    2026-12-03-metadata-off-product-branch R7) against its closed-world model
    (`fr.verification.gate_passes`): every pass an instance, `walks` ran or owed, an owed
    pass naming its tracker."""
    from fr.verification.gate_passes import parse

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    try:
        parse(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return [str(e)]
    return []


# Each fragment file's `repo:`, keyed on (path, mtime_ns, size): validating every fragment
# of a folder reads each sibling once instead of once per fragment, which made the
# folder check quadratic in the fragment count. An edited file has a new key.
_REPO_OF: dict[tuple[Path, int, int], object] = {}


def _fragments_beside(path: Path) -> list[Path]:
    """The fragments that must name the repo *path* does: the others of its folder, and in a
    feature of the clean layout, where no other file of the folder is one, the feature's
    other part."""
    if path.name == "acceptance.yaml":
        top = path.parent.parent if path.parent.name == AFTER else path.parent
        return [p for p in (top / path.name, top / AFTER / path.name) if p.is_file()]
    return sorted(path.parent.glob("*.yaml")) if path.name != LEGACY_FILE else []


def _fragment_repos(siblings: list[Path]) -> list[tuple[Path, object]]:
    """Each of *siblings* with its `repo:` value (None when unreadable or not a
    mapping: that sibling's own validation reports it)."""
    out: list[tuple[Path, object]] = []
    for sibling in siblings:
        try:
            st = sibling.stat()
        except OSError:
            continue
        key = (sibling, st.st_mtime_ns, st.st_size)
        if key not in _REPO_OF:
            try:
                other: Any = yaml.safe_load(sibling.read_text())
            except OSError, yaml.YAMLError:
                other = None
            _REPO_OF[key] = other.get("repo") if isinstance(other, dict) else None
        out.append((sibling, _REPO_OF[key]))
    return out


def _local_stamp_problems(fragment: Any) -> list[str]:
    """A `local` stamp only on a `local` row or set-status (spec
    2026-11-14-acceptance-local-status R7): its shape is the model's check."""
    out = [
        f"row {r.id}: carries a `local` stamp but its status is {r.status}, not local"
        for r in fragment.rows
        if r.local is not None and r.status != "local"
    ]
    out += [
        f"amendment {k} (row {a.row}): carries a `local` stamp but sets {a.status}, not local"
        for k, a in enumerate(fragment.amendments)
        if a.op == "set-status" and a.local is not None and a.status != "local"
    ]
    return out


def _matrix_strategy_problems(matrix: Any, repo_root: Path) -> list[str]:
    """Each row's `verify` resolves to a strategy or is `none` (spec
    2026-10-06-verification-strategies §B). It needs the repo, because a
    strategy may be repo-authored (`fr.verification.resolve`)."""
    from fr.verification.model import RESERVED, StrategyError
    from fr.verification.resolve import resolve_strategy

    out: list[str] = []
    seen: dict[str, str | None] = {}
    for row in matrix.rows:
        name = row.verify
        if name is None or name == RESERVED:
            continue
        if name not in seen:
            try:
                resolve_strategy(name, repo_root)
                seen[name] = None
            except StrategyError as e:
                seen[name] = str(e)
        if seen[name] is not None:
            out.append(f"row {row.id}: verify {name!r} does not resolve ({seen[name]})")
    return out


# --- usage ---------------------------------------------------------------


def validate_usage(path: Path) -> list[str]:
    """A usage file (spec `2026-09-25-lean-cost-aware-process-design.md` §5.B)
    against `UsageFile` — which also refuses two captures from one host and a
    host that is a name rather than a label."""
    from fr.usage.file import UsageFile

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    problems = _model_problems(UsageFile, data)
    if problems:
        return problems
    return _split_problems(UsageFile.model_validate(data))


_UNIT_KEY_RE = re.compile(r"^(step/[A-Za-z0-9_.-]+|phase/\d+/[A-Za-z0-9_.-]+|\(unattributed\))$")
_STEP_ROLES = frozenset({"main", "subagent"})
_UNIT_ROLES = frozenset({"executor", "reviewer", "agent", "orchestrator", "subagent"})


def _split_problems(usage: Any) -> list[str]:
    """The cost-evidence split (spec §C): role keys from the closed sets, unit
    keys that are unit keys or `(unattributed)`, no negative figure."""
    problems: list[str] = []

    def figure(where: str, f: Any) -> None:
        for name in ("usd", "turns", "input", "cache_write", "cache_read", "output"):
            value = getattr(f, name)
            if value is not None and value < 0:
                problems.append(f"{where}: negative figure `{name}`: {value}")

    for capture in usage.captures:
        for entry in capture.sessions:
            where = f"{capture.host}/{entry.session}"
            for role, steps in entry.steps_by_role.items():
                if role not in _STEP_ROLES:
                    problems.append(f"{where}: steps_by_role has unknown role `{role}`")
                for step, f in steps.items():
                    figure(f"{where}: steps_by_role.{role}.{step}", f)
            for unit, roles in entry.units.items():
                if not _UNIT_KEY_RE.match(unit):
                    problems.append(f"{where}: units key `{unit}` is not a unit key")
                for role, f in roles.items():
                    if role not in _UNIT_ROLES:
                        problems.append(f"{where}: units.{unit} has unknown role `{role}`")
                    figure(f"{where}: units.{unit}.{role}", f)
    return problems


def validate_followup(path: Path) -> list[str]:
    from fr.run.followup import Followup

    data, problems = _load_mapping(path)
    return problems if data is None else _model_problems(Followup, data)


def validate_tester_results(path: Path) -> list[str]:
    from fr.tester.pre import Results

    data, problems = _load_mapping(path)
    return problems if data is None else _model_problems(Results, data)


def validate_record(path: Path) -> list[str]:
    """A step record (spec `2026-09-25-lean-cost-aware-process-design.md`
    §5.C.1) against `StepRecord`. Which sections its step may carry needs the
    manifest, so that is `fr run resolve --record`'s check, not this one."""
    from fr.record.model import StepRecord

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    return _model_problems(StepRecord, data)


# --- spec ----------------------------------------------------------------
#
# Specs are hand-written Markdown with no schema, so the checks target the
# corruption this repo has actually produced: commit 7ece5a9 spliced a spec
# with `end = text.index("## Implementation Plans")`, matched an inline mention
# of that heading sitting BEFORE the replaced section, and re-appended the tail
# — ~640 duplicated lines and one heading fused mid-sentence. Nothing caught
# it. Both signals are checked below; measured against every spec in this repo,
# both are silent on all of them and both fire on the damaged file.

_FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(\S.*?)\s*$")

_SECTION_LEVEL = 3
"""Headings at this level or shallower name a *section*; deeper ones (`####`
notes, per-item headings) legitimately repeat and are not compared."""


def validate_spec(path: Path) -> list[str]:
    problems: list[str] = []
    seen: dict[tuple[int, str], int] = {}
    in_fence = False
    has_title = False

    for number, line in enumerate(path.read_text().splitlines(), start=1):
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING_RE.match(line)
        if m is None:
            continue
        level, text = len(m.group(1)), m.group(2)
        if level == 1:
            has_title = True

        # An inline-code span that never closes on a heading line: the heading
        # ran on into prose it was spliced into. A legitimate heading quoting
        # code (`### The `--yes` flag`) balances its backticks.
        if line.count("`") % 2:
            problems.append(
                f"line {number}: heading has an unclosed `` ` `` — a heading fused "
                f"mid-sentence? {line.strip()[:90]!r}"
            )

        if level <= _SECTION_LEVEL:
            key = (level, text)
            first = seen.get(key)
            if first is not None:
                problems.append(
                    f"line {number}: duplicated section heading {line.strip()[:90]!r} "
                    f"(already at line {first}) — a section block appears twice"
                )
            else:
                seen[key] = number

    if not has_title:
        problems.append("missing required `# ` title heading on the first heading level")

    # super-fr#1315: `## Test Plan` is a keyword heading. A near-miss
    # (`## 6. Test Plan (post-merge)`) reads as no Test Plan to every gate.
    from fr.spec import find_test_plan_heading, near_miss_message

    heading = find_test_plan_heading(path.read_text())
    if heading is not None and not heading.exact:
        problems.append(near_miss_message(heading))

    # Spec 2026-11-26-spec-requirements-table R7: from stamp 2 the requirements are
    # the `| ID | Requirement |` table. Function-local imports: the registry imports
    # this module at load. A file at 1 is stale, and its migration owns the form.
    from fr.artifacts.registry import ArtifactStampError, _read_spec_stamp
    from fr.requirements import table_form_problems

    try:
        stamp = _read_spec_stamp(path)
    except ArtifactStampError:
        stamp = None  # the stamp check reports it
    if stamp is not None and stamp >= 2:
        problems.extend(table_form_problems(path.read_text(), stamp))

    # Spec 2026-11-29-tester-gate-walker (Artifact versions): the instance grammar needs 3.
    from fr.artifacts.spec_instances import instance_grammar_problems

    problems.extend(instance_grammar_problems(path.read_text(), stamp))

    # Spec 2026-12-09-gates-and-queue R29b: from stamp 4 the gate `devops` is `ops-post`.
    from fr.artifacts.gate_names import OLD_NAMES, SPEC_VERSION, old_spec_gates

    if stamp is not None and stamp >= SPEC_VERSION:
        problems.extend(
            f"{where} writes the gate {OLD_NAMES}, which is `ops-post` from `fr_schema: "
            f"{SPEC_VERSION}` (gates-and-queue R29b)"
            for where in old_spec_gates(path.read_text())
        )

    # Spec 2026-11-04-repo-feature-settings R7, R8: a spec the repo's policy forbids.
    root = _checkout_of(path)
    if root is not None:
        from fr.settings import SettingsError, spec_policy_problems

        try:
            problems.extend(spec_policy_problems(root, path))
        except SettingsError as e:
            problems.append(str(e))
    return problems


def _checkout_of(path: Path) -> Path | None:
    """The checkout holding *path* (the nearest ancestor with a `.git`), or None."""
    for parent in path.resolve().parents:
        if (parent / ".git").exists():
            return parent
    return None


# --- epic ----------------------------------------------------------------
#
# Spec 2026-11-29-epics-architect R3: what one epic file alone can show wrong. Checks
# that read other files (the journal, the specs, a slug a live and an archived epic
# share) are `fr epic check`'s.


def _epic_slug(path: Path) -> str:
    """The slug of the chart at *path*: `<slug>/epic.md` in an epic root, else `<slug>.md`."""
    if path.name == "epic.md" and path.parent.name != "epics":
        return path.parent.name
    return path.stem


def validate_epic(path: Path) -> list[str]:
    from fr.epic.model import (
        BARE_ISSUE_RE,
        ID_RE,
        ORDER,
        RELATIONSHIPS,
        RELATIONSHIPS_SCHEMA,
        REPO_ISSUE_RE,
        SECTIONS,
        SLUG,
        EpicError,
        needs_cycle,
        parse_epic,
    )

    try:
        epic = parse_epic(path.read_text())
    except EpicError as e:
        return [str(e)]
    problems: list[str] = []

    if epic.title is None:
        problems.append("line 1: missing the `# ` title above the first section")
    for name in SECTIONS:
        if name not in epic.sections:
            problems.append(f"missing section `## {name}`")
    seen_sections: set[str] = set()
    last = -1
    for name, line in zip(epic.section_order, epic.heading_lines, strict=True):
        if name not in ORDER:
            continue
        if name in seen_sections:
            problems.append(f"line {line}: section `## {name}` appears twice")
            continue
        seen_sections.add(name)
        index = ORDER.index(name)
        if index < last:
            problems.append(
                f"line {line}: section `## {name}` is out of order "
                f"(the order is {', '.join(ORDER)}; `{RELATIONSHIPS}` is optional)"
            )
        last = max(last, index)
    if epic.holds_relationships and (epic.schema or 0) < RELATIONSHIPS_SCHEMA:
        problems.append(
            f"line {epic.section_lines[RELATIONSHIPS]}: a chart that holds `## {RELATIONSHIPS}` "
            f"is at schema {RELATIONSHIPS_SCHEMA}, and this one is stamped {epic.schema}: set "
            f"`fr_schema: {RELATIONSHIPS_SCHEMA}` (an older fr skips the table)"
        )

    def ids(rows: Any, prefix: str, table: str) -> set[str]:
        found: set[str] = set()
        for row in rows:
            if not ID_RE[prefix].match(row.id):
                problems.append(
                    f"line {row.line}: malformed {table} id `{row.id}` "
                    f"(expected {prefix}<n>, n from 1)"
                )
            elif row.id in found:
                problems.append(f"line {row.line}: duplicate {table} id {row.id}")
            found.add(row.id)
        return found

    ids(epic.decisions, "D", "decision")
    sub_ids = ids(epic.sub_features, "S", "sub-feature")
    ids(epic.open_questions, "Q", "open question")

    slugs: dict[str, int] = {}
    for sub in epic.sub_features:
        if not sub.slug:
            problems.append(f"line {sub.line}: sub-feature {sub.id} has no slug")
        elif sub.slug.startswith(".") or not re.fullmatch(SLUG, sub.slug):
            problems.append(
                f"line {sub.line}: sub-feature {sub.id}'s slug `{sub.slug}` is not a slug "
                "(no `/`, `:`, `#` or space, no leading dot)"
            )
        elif sub.slug in slugs:
            problems.append(
                f"line {sub.line}: sub-feature slug `{sub.slug}` is used twice "
                f"(already at line {slugs[sub.slug]})"
            )
        else:
            slugs[sub.slug] = sub.line
        for need in sub.needs:
            if need not in sub_ids:
                problems.append(
                    f"line {sub.line}: {sub.id}'s Needs names {need}, no sub-feature of this epic"
                )
    for question in epic.open_questions:
        for block in question.blocks:
            if block not in sub_ids:
                problems.append(
                    f"line {question.line}: {question.id}'s Blocks names {block}, "
                    "no sub-feature of this epic"
                )
    cycle = needs_cycle(epic.sub_features)
    if cycle is not None:
        problems.append(f"a Needs cycle: {' -> '.join(cycle)}")

    # The epic's own repo is the checkout's origin; a checkout with no readable origin
    # (a bare tree, a test fixture) leaves only what the file itself can show: the cells
    # agree with `issue:`, or with each other.
    from fr._hosts import origin_slug

    checkout = _checkout_of(path)
    origin = origin_slug(checkout) if checkout is not None else None
    own = origin.lower() if origin else None
    repo: str | None = own
    if epic.issue is not None:
        m = REPO_ISSUE_RE.match(epic.issue)
        if m is None:
            problems.append(f"issue: {epic.issue!r} is not <owner>/<repo>#<n>")
        elif own is not None and m.group("repo").lower() != own:
            problems.append(
                f"issue: {epic.issue} is in another repo than this one ({origin}): "
                "an epic's issue lives in the epic's own repo"
            )
        elif own is None:
            repo = m.group("repo").lower()
    first_ref: tuple[str, str] | None = None  # (the cell, its repo)
    for sub in epic.sub_features:
        cell = sub.issue
        if cell is None or BARE_ISSUE_RE.match(cell):
            continue
        m = REPO_ISSUE_RE.match(cell)
        if m is None:
            problems.append(
                f"line {sub.line}: {sub.id}'s Issue `{cell}` is neither empty nor an issue ref "
                "(#<n> or <owner>/<repo>#<n>)"
            )
        elif repo is not None and m.group("repo").lower() != repo:
            problems.append(
                f"line {sub.line}: {sub.id}'s Issue `{cell}` is in another repo than "
                + (f"this one ({origin})" if own is not None else f"the epic's issue {epic.issue}")
            )
        elif repo is None and first_ref is not None and m.group("repo").lower() != first_ref[1]:
            problems.append(
                f"line {sub.line}: {sub.id}'s Issue `{cell}` is in another repo than "
                f"`{first_ref[0]}`: an epic's sub-feature issues share one repo"
            )
        elif first_ref is None:
            first_ref = (cell, m.group("repo").lower())
    problems += _relationship_problems(epic, _epic_slug(path), repo)
    return problems


_LEGAL_TO = {
    "part-of": "epic:<slug>",
    "needs": "epic:<slug> or epic:<slug>#S<n>",
    "related": "epic:<slug>, epic:<slug>#S<n>, #<n> or <owner>/<repo>#<n>",
}


def _relationship_problems(epic: Any, slug: str, repo: str | None) -> list[str]:
    """What the `## Relationships` rows of one chart show wrong on their own (spec
    2026-12-batch-epic-relationships R1-R3); every other chart is `fr epic check`'s."""
    from fr.epic.model import BARE_ISSUE_RE, EPIC_REF_RE, ID_RE, KINDS, REPO_ISSUE_RE

    problems: list[str] = []
    subs = {s.id for s in epic.sub_features}
    decisions = {d.id: d for d in epic.decisions}
    seen_ids: set[str] = set()
    ends: dict[tuple[str, str | None, str], str] = {}
    overviews: list[str] = []
    for row in epic.relationships:
        at = f"line {row.line}: {row.id}"
        if not ID_RE["L"].match(row.id):
            problems.append(f"line {row.line}: malformed relationship id `{row.id}` (L<n>)")
        elif row.id in seen_ids:
            problems.append(f"line {row.line}: duplicate relationship id {row.id}")
        seen_ids.add(row.id)
        if row.kind not in KINDS:
            problems.append(f"{at}'s Kind `{row.kind}` is not part-of, needs or related")
        if not row.why.strip():
            problems.append(f"{at} has no Why: a relationship says why it is there")
        if row.source is not None:
            if not ID_RE["S"].match(row.source):
                problems.append(f"{at}'s From `{row.source}` is neither empty nor S<n>")
            elif row.source not in subs:
                problems.append(f"{at}'s From names {row.source}, no sub-feature of this epic")
        m = EPIC_REF_RE.match(row.target)
        issue = REPO_ISSUE_RE.match(row.target)
        legal = {
            "part-of": m is not None and m.group("child") is None,
            "needs": m is not None,
            "related": m is not None or issue is not None or bool(BARE_ISSUE_RE.match(row.target)),
        }.get(row.kind, True)
        if not legal:
            problems.append(f"{at}'s To `{row.target}` is not {_LEGAL_TO[row.kind]}")
        elif issue is not None and repo is not None and issue.group("repo").lower() != repo:
            problems.append(
                f"{at}'s To `{row.target}` is in another repo than this chart's ({repo}): "
                "relationships stay in one repository"
            )
        if m is not None and m.group("slug") == slug:
            problems.append(f"{at} links its own chart: within a chart, use Needs")
        if row.kind == "part-of":
            overviews.append(row.id)
            if row.source is not None:
                problems.append(f"{at} is part-of: its From must be empty (a whole chart)")
            if len(overviews) > 1:
                problems.append(
                    f"{at}: more than one part-of ({', '.join(overviews)}): "
                    "a chart is part of one overview"
                )
        if row.binding and (row.source is None or m is None or m.group("child") is None):
            problems.append(
                f"{at} binds (Decision {row.decision}), so it names a child at both ends: "
                "From S<n>, To epic:<slug>#S<n>"
            )
        key = (row.kind, row.source, row.target)
        if key in ends:
            problems.append(f"{at} repeats {ends[key]}: the same Kind, From and To")
        else:
            ends[key] = row.id
        if row.decision is not None:
            if not ID_RE["D"].match(row.decision):
                problems.append(f"{at}'s Decision `{row.decision}` is neither empty nor D<n>")
            elif row.decision not in decisions:
                problems.append(f"{at}'s Decision names {row.decision}, no decision of this epic")
            elif decisions[row.decision].text.strip().lower() == "withdrawn":
                problems.append(f"{at}'s Decision {row.decision} is withdrawn: it can bind nothing")
    return problems


# --- profiles ------------------------------------------------------------


_PROFILES_SERVICE_KEYS = ("forge", "ci", "tracking")
_PROFILES_LEGACY_KEYS = ("backend", "host")
_PROFILES_V2_KEYS = ("schema_version", "profiles", "default", "forge", "ci", "tracking")


def _reach_problems(data: dict[str, Any]) -> list[str]:
    """Every profile whose `reach:` is malformed (spec 2026-12-batch-station-bindings R8), at
    every version: an unknown profile key is tolerated by every released fr."""
    from fr.stations.reach import profiles_problem, reach_problem

    profiles = data.get("profiles")
    if (shape := profiles_problem(profiles)) is not None:
        return [shape]
    return [
        f"profile `{escape_hidden(str(name))}`: {why}"
        for name, entry in (profiles or {}).items()
        if (why := reach_problem(entry)) is not None
    ]


def validate_profiles(path: Path) -> list[str]:
    """`.devcontainer/fr-profiles.yaml` (spec
    `2026-09-28-fr-profiles-services-design.md` §3.D.4).

    A version-2 file (a stamp past 1 or any service block — the resolver's own
    test, `fr.services.resolve.is_version_two`) is checked through the live
    service models: an unknown or deferred type (`jenkins`/`jira` name the
    follow-up), a cross-forge tracker and a missing required host all fail, and
    so does a leftover top-level `backend:`/`host:`, which the resolver would
    silently ignore, and any other top-level key outside the v2 shape (a typo
    such as `trackng:` would otherwise fall back to the forge's own tracker).
    With no `forge:` the cross-service rules run against the forge derived
    offline, as the resolver derives it. A version-1 file is checked through the frozen
    `fr.services.legacy.ProfilesV1` — the only reader of that shape; that it is
    stale is the stamp check's business, not this one's.
    """
    from pydantic import ValidationError

    from fr.services.legacy import ProfilesV1
    from fr.services.model import (
        CiService,
        ForgeService,
        ServicesError,
        TrackingService,
        validate_services,
    )
    from fr.services.resolve import is_version_two, resolve_forge

    data, problems = _load_mapping(path)
    if problems or data is None:
        return problems
    if not is_version_two(data):
        return _model_problems(ProfilesV1, data) + _reach_problems(data)

    problems = [
        f"top-level `{key}:` is a version-1 key; at version 2 the forge is declared as "
        f"`forge: {{type: ..., host: ...}}` and `{key}:` is ignored"
        for key in _PROFILES_LEGACY_KEYS
        if key in data
    ]
    from fr.ops.profile import gates_problem

    profiles = data.get("profiles")
    if isinstance(profiles, dict):
        problems += [
            f"profile `{escape_hidden(str(name))}`: {why}"
            for name, entry in profiles.items()
            if (why := gates_problem(entry)) is not None
        ]
    problems += _reach_problems(data)
    problems += [
        f"unknown top-level key `{escape_hidden(str(key))}:` (expected one of "
        f"{', '.join(_PROFILES_V2_KEYS)}) — a misspelt service falls back to its default"
        for key in data
        if key not in _PROFILES_V2_KEYS and key not in _PROFILES_LEGACY_KEYS
    ]
    models: dict[str, Any] = {"forge": ForgeService, "ci": CiService, "tracking": TrackingService}
    parsed: dict[str, Any] = {}
    for key, model in models.items():
        if key not in data:
            continue
        if not isinstance(data[key], dict):
            problems.append(f"`{key}` must be a mapping with a `type`, got {data[key]!r}")
            continue
        try:
            parsed[key] = model.model_validate(data[key])
        except ValidationError as e:
            for err in e.errors():
                field = _loc((key, *err["loc"]))
                if err["type"] == "missing":
                    problems.append(f"missing required field `{field}`")
                else:
                    msg = str(err["msg"]).removeprefix("Value error, ")
                    problems.append(f"invalid field `{field}`: {msg}")
    if len(parsed) == len([k for k in models if k in data]):
        # The cross-service rules need the forge. An undeclared one is derived
        # offline exactly as the resolver derives it (origin remote, leniently —
        # phase-2 review r2), so a file `resolve_services` would refuse cannot
        # pass here. An undeclared ci or tracking is the forge's own, which
        # those rules always accept.
        forge = parsed.get("forge")
        if forge is None:
            derived = resolve_forge(path.parent.parent, lenient=True)
            forge = ForgeService(type=derived.type, host=derived.host)
        try:
            validate_services(
                forge,
                parsed.get("ci") or CiService(type="none"),
                parsed.get("tracking") or TrackingService(type=forge.type),
            )
        except ServicesError as e:
            problems.append(str(e))
    return problems


def validate_consumer_pipeline(path: Path) -> list[str]:
    """A version-2 consumer pipeline (spec 2026-12-02-consumer-ci-pin R3): every super-fr
    install line is the pinned line `fr.acceptance.pin.PIN_RE` reads, naming a `v` tag.
    A version-1 file is reported stale before this runs (`fr.artifacts.validate`)."""
    from fr.acceptance.pin import PIN_RE
    from fr.artifacts.pipeline_text import facts_of_file

    facts = facts_of_file(path)
    if facts is None:
        return [f"{path.name} is not at a consumer pipeline's scaffold path"]
    problems: list[str] = []
    for install in facts.installs:
        m = PIN_RE.search(facts.lines[install.index])
        if m is None:
            problems.append(
                f"line {install.index + 1}: the fr install is not pinned to a release commit "
                "— run `fr migrate artifacts --yes`"
            )
    return problems


def validate_agents(path: Path) -> list[str]:
    """`.claude/agents/<name>.md` for each agent fr ships (spec
    `2026-10-07-cloud-triage-design` §H, R19; the kind's `owns` leaves a repo's own
    `fr-*.md` alone, p7-r5): front matter parses, `name` is the file's own, and the
    stamp is present. An absent stamp would otherwise read as version 1 and pass as
    current, so it is checked here, by name. A missing sibling is the repo-level
    check in `fr.artifacts.validate`."""
    from fr.agents import AGENT_NAMES, STAMP_KEY

    m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", path.read_text(encoding="utf-8"), re.DOTALL)
    if m is None:
        return ["no front matter: an agent file starts with a `---` block naming the agent"]
    try:
        data: Any = yaml.safe_load(m.group(1))
    except yaml.YAMLError as e:
        return [f"front matter is not valid YAML: {e}"]
    if not isinstance(data, dict):
        return ["front matter is not a mapping"]
    problems: list[str] = []
    name = data.get("name")
    if name != path.stem:
        problems.append(f"front matter `name` is {name!r}, but the file is {path.name}")
    if path.stem in AGENT_NAMES and STAMP_KEY not in data:
        problems.append(
            f"unstamped: `{STAMP_KEY}` is absent from the front matter — run "
            f"`fr migrate artifacts --yes` (or `fr init agents`) to re-render it"
        )
    return problems


# --- the moved configuration kinds (spec 2026-11-19-event-driven-a-la-carte S1 §D) ---------
#
# Each validator is the reader the file already has: what fr would refuse when reading it.


def _reader_problems(path: Path, read: Callable[[Path], object]) -> list[str]:
    try:
        read(path)
    except Exception as e:  # noqa: BLE001 — every reader's own refusal is the problem
        return [str(e)]
    return []


def validate_workflow_config(path: Path) -> list[str]:
    """A repo workflow manifest: `fr workflow check`'s parse and structural checks."""
    from fr.workflow.check import check_workflow
    from fr.workflow.model import parse_manifest

    try:
        manifest = parse_manifest(path.read_text())
    except Exception as e:  # noqa: BLE001 — WorkflowError, or an unreadable file
        return [str(e)]
    return check_workflow(manifest, None)


def validate_verification_config(path: Path) -> list[str]:
    """A repo verification strategy: `fr verification check`'s parse and checks."""
    from fr.verification.check import check_strategy
    from fr.verification.model import parse_strategy

    try:
        manifest = parse_strategy(path.read_text(), str(path))
    except Exception as e:  # noqa: BLE001 — VerificationError, or an unreadable file
        return [str(e)]
    return check_strategy(manifest)


def validate_models_config(path: Path) -> list[str]:
    from fr.models import load_models

    return _reader_problems(path, load_models)


def validate_trackers_config(path: Path) -> list[str]:
    from fr.tracker.model import load_trackers

    return _reader_problems(path, load_trackers)


def validate_plan_config(path: Path) -> list[str]:
    """The plan format: a YAML mapping (what `validate-plans.sh` and `fr repair` read)."""
    return _load_mapping(path)[1]


def validate_settings_location(path: Path) -> list[str]:
    """The settings file at either location: the settings model (`fr.settings.load`)."""
    from fr.settings.load import parse_settings_text

    return _reader_problems(
        path, lambda p: parse_settings_text(p.read_text(), source=str(p), servable=False)
    )


def validate_isolation_allow(path: Path) -> list[str]:
    """The base-clone edit allowlist: one glob a line (`#` comments, blanks ignored)."""
    import fnmatch

    problems: list[str] = []
    for n, line in enumerate(path.read_text().splitlines(), start=1):
        glob = line.strip()
        if not glob or glob.startswith("#"):
            continue
        if glob.count("[") != glob.count("]"):
            problems.append(f"line {n}: `{glob}` has an unbalanced `[`")
            continue
        try:
            re.compile(fnmatch.translate(glob))
        except re.error as e:
            problems.append(f"line {n}: `{glob}` is not a glob ({e})")
    return problems


def validate_quiet_config(path: Path) -> list[str]:
    """A product `.fr/` file moved to `fr-config` (R11): its YAML parses to a mapping;
    `candidate-install` (a program) is not YAML."""
    if path.suffix != ".yaml":
        return []
    return _load_mapping(path)[1]
