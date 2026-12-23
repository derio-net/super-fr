"""Parser for v2 plan-as-folder format.

Loads `_meta.yaml` and per-phase yaml files (`NN.yaml`) from a plan
folder, validates them against the pydantic schemas in `fr.types`,
and returns an immutable `Plan` dataclass.

Design rationale lives in:
  docs/fr/specs/2026-05-06-vk-rebuild-state-machine-design.md

Key invariants enforced here:
  - The directory must contain `_meta.yaml` (otherwise it's not a v2 plan).
  - The plan's `fr_version` constraint (when present) must be satisfiable by the
    installed `fr` package (otherwise we'd produce wrong renders).
  - All errors surface as `PlanSchemaError` with the offending file
    in the message — no naked pydantic/packaging exceptions leak out.
"""

from __future__ import annotations

import importlib.metadata
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version
from pydantic import Field

from fr import refs
from fr._urls import is_cross_repo_spec
from fr.types import PhaseDoc, PhaseHeader, PlanMeta
from fr.version_floor import admits
from fr.yamlio import load_foreign


class PlanSchemaError(Exception):
    pass


@dataclass(frozen=True)
class DispatchSnapshot:
    """Inputs at one fetched fr commit. Physical names never replace cursor names."""

    commit: str
    directory: str
    files: Mapping[str, str]
    spec: str
    spec_text: str
    product: str
    """Repository that owns the pushed inputs, independent of the issue tracker."""


@dataclass(frozen=True)
class Plan:
    dir: Path  # absolute path to the plan folder
    meta: PlanMeta
    phases: tuple[PhaseDoc, ...]
    repo_root: Path | None = None  # absolute path to the git repo root, if discoverable
    # Raw plan texts, loaded by parse() so the (I/O-free) renderer can embed
    # them in Issue bodies. `prose` is `_prose.md`
    # verbatim (None when absent); `phase_texts` maps phase NUMBER → raw
    # `NN.yaml` file content. Defaults keep direct `Plan(...)` constructions
    # (tests, builders) valid — enrichment then degrades to nothing.
    prose: str | None = None
    phase_texts: Mapping[int, str] = field(default_factory=dict)
    # Lifecycle-resolved repo-relative spec path, loaded by parse() so the
    # (I/O-free) renderer can link the spec's CURRENT location even after
    # it archives to implemented/specs/ (2026-06-06 spec-path-repair).
    # None when meta.spec is unset, cross-repo, or unresolvable.
    spec_path: str | None = None
    # The file that is, where `spec_path` is the name a run cursor's reader is given it
    # (`fr.artifacts.emitted`): under quiet and stealth the two are not one path.
    spec_found: Path | None = None
    # A quiet or stealth plan whose product checkout could not be named (gh#1438): its
    # feature's workspace is gone, or a stealth plan is read from neither the workspace
    # nor the base clone. `repo_root` is then the toplevel HOLDING the plan (the `fr`
    # worktree or tracking clone), so settings, the acceptance fold and repo config read
    # from there are the placement's, not the product's. Always False otherwise.
    checkout_unnamed: bool = False
    snapshot: DispatchSnapshot | None = None
    pinned: DispatchSnapshot | None = None
    """Under quiet, the plan and spec bytes at the commit the plan's merged dispatch pin
    names, set only once the pin is verified (`fr.placement.dispatch_pin.verified`): what
    a runner is given. `snapshot` stays the tip read, which tracking writes start from."""

    @property
    def prose_path(self) -> Path:
        return self.dir / "_prose.md"

    @property
    def repo_relative_dir(self) -> Path:
        """Plan dir relative to `repo_root`; falls back to `dir` if root unknown.

        Used by the renderer for the Issue-body `📋 Plan:` line so dispatched
        bodies don't leak the dispatcher's local filesystem layout.
        """
        if self.snapshot is not None:
            return Path(self.snapshot.directory)
        if self.repo_root is None:
            return self.dir
        try:
            return self.dir.relative_to(self.repo_root)
        except ValueError:
            pass
        # A quiet or stealth plan sits below its artifact root, outside the product
        # checkout: name it as the placement branch does (review F1 of PR #1437: the
        # absolute fallback put the operator's path in Issue bodies).
        from fr.artifacts.clean_layout import feature_at

        root = self.artifact_root
        if root is not None and (placed := feature_at(root)) is not None:
            root = placed[0]
        if root is not None:
            try:
                return self.dir.relative_to(root)
            except ValueError:
                pass
        return self.dir

    @property
    def artifact_root(self) -> Path | None:
        """The artifact root this plan hangs from: by the layout rule (spec 2026-11-04
        R1), the directory above its plans directory, live or archived, under every
        placement. Under `repo` that is `repo_root`; under quiet or stealth it is the
        feature root in the `fr` worktree or tracking clone, below `repo_root`. Falls
        back to `repo_root` for a plan outside the layout."""
        from fr.artifacts.paths import plan_layout_root

        return plan_layout_root(self.dir) or self.repo_root

    @property
    def spec_file(self) -> Path | None:
        """The resolved spec file (None when the spec is unset, cross-repo or
        unresolvable)."""
        if self.spec_found is not None:
            return self.spec_found
        root = self.artifact_root
        if self.spec_path is None or root is None:
            return None
        return root / self.spec_path


def _find_repo_root(start: Path) -> Path | None:
    """Walk up from `start` looking for a `.git` directory.

    Filesystem-only — no shell-out to git. Returns None if `.git` is
    not found before reaching the filesystem root.
    """
    cur = start.resolve()
    while True:
        if (cur / ".git").exists():
            return cur
        if cur.parent == cur:  # reached fs root
            return None
        cur = cur.parent


# Phase yaml filenames are exactly two digits: `01.yaml` through `99.yaml`, plus
# the historical `00.yaml` in an archive.
# Plans with 100+ phases would be a smell; if that ever becomes real, bump
# this to three digits and revisit the spec's per-phase decomposition guidance.
_PHASE_FILE_RE = re.compile(r"^(\d{2})\.yaml$")

# Cached at module-import time because `importlib.metadata.version()` is not
# free. A long-lived process (a runner bridge) is respawned to pick up an
# upgraded `fr`, so a stale cache is not a real concern — the new process
# always re-reads the metadata.
INSTALLED_FR_VERSION = importlib.metadata.version("fr")


def _installed_has_outgrown(spec: SpecifierSet, installed: Version) -> bool:
    """Is every bound that excludes `installed` at or below it?

    True for a stale ceiling (`<5.0.0` under 5.0.0) or a pin (`==4.0.0`): the fix
    is on the plan's side. False when some excluding bound is ABOVE `installed`
    (`>=99.0.0`): the plan needs a newer fr, and installing one is the fix.
    """
    for s in spec:
        if admits(str(s), installed):
            continue
        try:
            bound = Version(s.version.removesuffix(".*"))
        except InvalidVersion:
            return False
        # `>X` excludes X itself, so a `>` bound EQUAL to the installed version
        # is still a plan that wants a newer fr (migrate treats `>` as a floor
        # problem and does nothing, so "run migrate" would leave the user stuck).
        if bound > installed or (s.operator == ">" and bound == installed):
            return False
    return True


def _enforce_fr_version(plan_dir: Path, declared: object) -> None:
    """Refuse the plan when the installed fr is outside its `fr_version`.

    Takes the raw declared value rather than a validated `PlanMeta` so it can
    run before schema validation — see `parse`. A non-string (or absent)
    value is left to `PlanMeta` to reject with a type error; this function
    only answers the version question.
    """
    if not declared:
        return
    if not isinstance(declared, str):
        return
    try:
        spec = SpecifierSet(declared)
    except InvalidSpecifier as e:
        raise PlanSchemaError(f"_meta.yaml: invalid fr_version {declared!r}: {e}") from e
    try:
        installed = Version(INSTALLED_FR_VERSION)
    except InvalidVersion as e:  # pragma: no cover — installed version comes from packaging
        raise PlanSchemaError(
            f"installed fr version {INSTALLED_FR_VERSION!r} is not a valid PEP 440 version: {e}"
        ) from e
    if not admits(spec, installed):
        if _installed_has_outgrown(spec, installed):
            # The plan is behind this fr, not ahead of it. Installing a version
            # the constraint admits would be a DOWNGRADE, so never say to; the
            # repair that widens a stale ceiling is the way forward.
            raise PlanSchemaError(
                f"plan {plan_dir} requires fr_version {declared} "
                f"but installed is {INSTALLED_FR_VERSION}. The plan is stale, not the "
                f"install: run `fr migrate artifacts --yes` to widen its ceiling "
                f"(a bound it cannot widen is reported for a hand edit)."
            )
        raise PlanSchemaError(
            f"plan {plan_dir} requires fr_version {declared} "
            f"but installed is {INSTALLED_FR_VERSION}. "
            f"To upgrade: uv tool install --force "
            f'"fr @ git+https://github.com/derio-net/super-fr@vX.Y.Z#subdirectory=packages/fr" '
            f"where X.Y.Z is a version satisfying {declared}."
        )


def parse(
    plan_dir: Path,
    *,
    enforce_fr_version: bool = True,
    say_unnamed: bool = True,
    cross_feature: bool = False,
) -> Plan:
    """Load and validate a v2 plan folder.

    Raises `PlanSchemaError` for any of:
      - `plan_dir` is not a directory
      - missing `_meta.yaml` (looks like a v1 plan)
      - `_meta.yaml` fails schema validation
      - `fr_version` is malformed or unsatisfiable by the installed fr, and
        `enforce_fr_version` is True
      - any `NN.yaml` is malformed yaml or fails schema validation

    `enforce_fr_version` (spec §3.E.1, artifact-migration-framework) defaults
    to **on** — safety stays the default, so every existing caller keeps
    today's behavior with no code change. The gate exists to stop an
    incompatible `fr` from *executing* a plan (`fr apply`, `fr_dispatch`,
    `fr pickup`); it must never apply to a purely historical read.
    `fr.spec.compute_status` is the one caller that passes `False`, so an
    archived plan (which records what shipped, under whatever `fr` shipped
    it — spec §2 non-goal: archives are never migrated, save the one
    `drop-vk-version` repair, `fr.artifacts.plan_vk_version`) still reports
    its real state instead of `PlanSchemaError` degrading it to
    `state="Missing"`.

    `cross_feature` reads the metadata through the same in-memory migrations as
    `ArtifactView.every` (quiet-cutover R27). A frozen plan's ceiling can then
    widen without editing it. The resulting constraint is still enforced.

    `say_unnamed` (review p8-r7, spec 2026-12-09-quiet-cutover R25) defaults to on: a
    quiet or stealth plan whose product checkout cannot be named is said on stderr
    (gh#1438). The structure read of `fr validate artifacts` passes `False`: it reads no
    settings, fold or repo config, so the advice to run from the feature's workspace is
    wrong there, and a fresh quiet clone printed it once per live plan. `Plan.checkout_unnamed`
    is set either way.
    """
    named = Path(os.path.abspath(plan_dir))
    plan_dir = Path(plan_dir).resolve()
    if not plan_dir.is_dir():
        raise PlanSchemaError(f"not a directory: {plan_dir}")
    # A live symlink into an archive must not inherit historical numbering.
    read_archive = named == plan_dir
    if not read_archive:
        from fr.artifacts.clean_layout import archived_plan

        read_archive = archived_plan(named)
    parsed = parse_folder(
        plan_dir,
        enforce_fr_version=enforce_fr_version,
        cross_feature=cross_feature,
        read_archive=read_archive,
    )
    return _locate(parsed, say_unnamed)


class _ZeroHeader(PhaseHeader):
    number: int = Field(strict=True, ge=0, le=0)


class _ZeroPhase(PhaseDoc):
    phase: _ZeroHeader


def read_phase(path: Path, raw: str) -> PhaseDoc:
    """Read an existing phase, keeping all the ordinary checks except the archived zero."""
    if path.name == "00.yaml":
        from fr.artifacts.clean_layout import archived_plan

        if archived_plan(path.parent):
            return _ZeroPhase.model_validate(load_foreign(raw))
    return PhaseDoc.model_validate(load_foreign(raw))


def parse_folder(
    plan_dir: Path,
    *,
    files: Mapping[str, str] | None = None,
    enforce_fr_version: bool = True,
    cross_feature: bool = False,
    read_archive: bool = False,
) -> Plan:
    """Parse disk or committed file texts before resolving placement-specific names.

    Only a read of an existing folder may use historical numbering. Newly migrated
    folders (even in an archive) and committed dispatch inputs use the live schema.
    """
    meta_path = plan_dir / "_meta.yaml"
    if not (meta_path.exists() if files is None else meta_path.name in files):
        raise PlanSchemaError(
            f"{plan_dir} is not a v2 plan (no _meta.yaml). "
            f"Run `fr migrate v1-to-v2` first if migrating from v1."
        )
    try:
        text = meta_path.read_text() if files is None else files[meta_path.name]
        if cross_feature:
            from fr.artifacts.view import _as_current

            text = _as_current("plan", meta_path.name, text)
        raw_meta = load_foreign(text)
    except Exception as e:
        raise PlanSchemaError(f"_meta.yaml: {e}") from e

    # The `fr_version` gate runs on the RAW mapping, BEFORE schema validation
    # (review r5-b4). `PlanMeta` is `extra="forbid"`, so a plan carrying a key
    # this fr does not know is a hard parse failure — and validating first
    # meant the version floor, the one message that says "upgrade fr", was
    # never reached. fr 3.x meeting 4.0.0's `workflow:` key therefore died on
    # pydantic's `extra_forbidden` instead of the floor the plan carries
    # precisely to be understood by an old reader. The gate is the plan's way
    # of telling an older fr not to try, so it has to be answerable by an fr
    # that cannot parse the rest of the file.
    if enforce_fr_version and isinstance(raw_meta, dict):
        _enforce_fr_version(plan_dir, raw_meta.get("fr_version"))

    try:
        meta = PlanMeta.model_validate(raw_meta)
    except Exception as e:
        raise PlanSchemaError(f"_meta.yaml: {e}") from e

    indexed_phase_files: list[tuple[int, Path]] = []
    entries = plan_dir.iterdir() if files is None else (plan_dir / n for n in files if "/" not in n)
    for p in entries:
        m = _PHASE_FILE_RE.match(p.name)
        if m:
            indexed_phase_files.append((int(m.group(1)), p))
    indexed_phase_files.sort(key=lambda pair: pair[0])

    phases: list[PhaseDoc] = []
    phase_texts: dict[int, str] = {}
    for _, f in indexed_phase_files:
        try:
            raw = f.read_text() if files is None else files[f.name]
            if read_archive and files is None:
                doc = read_phase(f, raw)
            else:
                doc = PhaseDoc.model_validate(load_foreign(raw))
        except Exception as e:
            raise PlanSchemaError(f"{f.name}: {e}") from e
        if files is not None and f.name != f"{doc.phase.number:02d}.yaml":
            raise PlanSchemaError(f"{f.name} declares phase {doc.phase.number}")
        phases.append(doc)
        # Keyed by the PARSED phase number (not the filename index) — the
        # renderer looks up by `phase.phase.number`.
        phase_texts[doc.phase.number] = raw

    prose_path = plan_dir / "_prose.md"
    try:
        if files is None:
            prose = prose_path.read_text() if prose_path.exists() else None
        else:
            prose = files.get(prose_path.name)
    except (OSError, UnicodeError) as e:
        raise PlanSchemaError(f"{prose_path.name}: {e}") from e

    return Plan(plan_dir, meta, tuple(phases), prose=prose, phase_texts=phase_texts)


def _locate(parsed: Plan, say_unnamed: bool) -> Plan:
    plan_dir, meta = parsed.dir, parsed.meta
    repo_root = _find_repo_root(plan_dir)

    from fr.artifacts.paths import plan_layout_root, product_checkout_for
    from fr.placement.unconverted import product_of

    # Read through the copy of a conversion made here, which is in no checkout of its own.
    copied = product_of(plan_dir)
    if copied is not None:
        repo_root = copied[0]

    # A quiet or stealth plan hangs from a feature root BELOW the `fr` worktree's or
    # tracking clone's toplevel. It belongs to the product checkout whose artifact root
    # that is (debug journal 2026-11-13-placement-plan-paths): `repo_root` names that
    # checkout, and `spec_path` is relative to the plan's artifact root, the run
    # cursor's convention, so the same `<specs dir>/<file>` under every placement.
    layout = plan_layout_root(plan_dir)
    off_product = (
        layout is not None and repo_root is not None and layout.resolve() != repo_root.resolve()
    )
    spec_path: str | None = None
    spec_found: Path | None = None
    if meta.spec and repo_root is not None and not is_cross_repo_spec(meta.spec):
        # During a move back the restored folder is already in the product,
        # but the placement switch still points at the other copy of its spec.
        if layout is not None:
            res = refs.resolve_spec_ref_below(meta.spec, layout.resolve())
            if res.path is not None:
                spec_found = res.path
                spec_path = refs.spec_rel(res.path, layout.resolve())
        else:
            res = refs.resolve_spec_ref(meta.spec, repo_root)
            if res.path is not None:
                spec_path = res.path.relative_to(repo_root).as_posix()
    checkout_unnamed = False
    if off_product:
        assert layout is not None and repo_root is not None
        named = copied[1] if copied is not None else product_checkout_for(layout, repo_root)
        if named is None:
            checkout_unnamed = True
            if say_unnamed:
                _say_checkout_unnamed(plan_dir, repo_root)
        else:
            repo_root = named

    return Plan(
        dir=plan_dir,
        meta=meta,
        phases=parsed.phases,
        repo_root=repo_root,
        prose=parsed.prose,
        phase_texts=parsed.phase_texts,
        spec_path=spec_path,
        spec_found=spec_found,
        checkout_unnamed=checkout_unnamed,
    )


_SAID_UNNAMED: set[Path] = set()
"""The plans `_say_checkout_unnamed` already named in this process: said once each."""


def _say_checkout_unnamed(plan_dir: Path, toplevel: Path) -> None:
    """Tell the reader, once per plan per process, that a quiet or stealth plan is read
    against the toplevel holding it because no product checkout could be named (gh#1438).
    On stderr, so a command's output stays parseable."""
    import sys

    from fr.artifacts.paths import plan_id

    key = Path(plan_dir).resolve()
    if key in _SAID_UNNAMED:
        return
    _SAID_UNNAMED.add(key)
    print(
        f"fr: no product checkout can be named for the plan {plan_id(key)} ({key}); its "
        f"settings, acceptance fold and repo config are read from {toplevel}, which holds "
        "it. Run from the feature's workspace (or set FR_REPO_ROOT to it) to read the "
        "product's.",
        file=sys.stderr,
    )


def clear_checkout_notices() -> None:
    """Forget which plans were said to have no product checkout (tests)."""
    _SAID_UNNAMED.clear()


def parse_strict(plan_dir: Path) -> Plan:
    """`parse()` plus the folder-level invariants of the parity contract.

    The cncd schema-parity harness (cnc-fr spec 2026-07-02, §3.3) pins
    the plan-as-folder contract that cncd's Go parser must mirror. Two
    invariants live at folder level rather than in the pydantic models,
    so `parse()` cannot enforce them without breaking wild plans:

      - `_prose.md` is mandatory. Every authoring path (`fr plan
        create`, `fr plan rework`) writes it; a folder without one is
        not a complete v2 plan.
      - Phase numbers are contiguous 1..N (and at least one phase
        exists). `parse()` tolerates gaps because historical plans
        carry them; new-world consumers must not.

    `parse()` itself stays lenient — the bridge keeps skipping
    gracefully and `prose=None` plans keep parsing. Use this entry
    point wherever the corpus contract applies (the fixtures corpus
    test, ingestion-bound tooling).

    Raises `PlanSchemaError` — same class, same "name the offending
    file" doctrine as `parse()`.
    """
    plan = parse(plan_dir)
    if plan.prose is None:
        raise PlanSchemaError(f"{plan.dir}: missing _prose.md (mandatory in strict/parity mode)")
    numbers = [p.phase.number for p in plan.phases]
    if not numbers:
        raise PlanSchemaError(f"{plan.dir}: no phase files (NN.yaml) found")
    expected = list(range(1, len(numbers) + 1))
    if numbers != expected:
        raise PlanSchemaError(
            f"{plan.dir}: phase numbers must be contiguous 1..{len(numbers)}, got {numbers}"
        )
    return plan
