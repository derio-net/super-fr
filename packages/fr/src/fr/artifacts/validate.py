"""`fr validate artifacts` — the structural gate every version ships (spec §3.F).

Two halves per artifact, in this order and no other:

1. **The stamp.** Unreadable → fail. *Newer* than this fr → fail closed with an
   upgrade message and stop, because an artifact from the future cannot be
   checked against a schema that does not know it yet, and rewriting it is a
   spec §2 non-goal (no downgrades). *Older* → fail as stale and stop, naming
   `fr migrate artifacts`: validating a v1 file against the v2 schema would
   report the migration's absence as a dozen structural errors.
2. **The structure**, through the kind's own validator
   (`fr.artifacts.structure`), reached as `kind.validate`.

The walk is `iter_paths_of` over `ARTIFACT_KINDS`, so this module names no
artifact kind at all: adding a kind to the registry extends the validator with
no edit here (`tests/unit/test_tripwire_artifact_kinds.py` pins that nothing
outside the registry enumerates kinds).

A failing artifact never stops the others. The report is the whole tree's
answer — an operator fixing a corrupted repo wants every problem at once, not
one per run. "Failing" includes the file-system answers, not just the schema
ones: a locator match that is a DIRECTORY, a file this process cannot read, or
bytes that are not UTF-8 are all reported by path (review r5-e11). Each of
those used to escape as a traceback or — worse, for the directory — be filtered
out by `iter_paths_of`'s `is_file()` and never mentioned again.

**Workflow manifests are deliberately NOT an artifact kind** (review r5-e11).
`.fr/workflows/*.yaml` is a repo-authored *shape*, not a
generated artifact: it has no stamp, no migration and no `current_version`,
and `fr workflow check` is its validator. Registering it would mean inventing
all three. But a repo whose shapes do not parse is broken in exactly the way
this command exists to report, so `validate_repo` runs `check_workflow` over
them and reports the findings — under the `workflow` label, without the
manifests becoming migratable.
"""

from __future__ import annotations

import shlex
import shutil
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache, partial
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts.inflight import Doubt, InFlight
from fr.artifacts.layout import layout_for, repo_rel
from fr.artifacts.registry import (
    ARTIFACT_KINDS,
    ArtifactKind,
    ArtifactStampError,
    UnknownArtifactKindError,
    artifact_kind,
    iter_paths_of,
    placement_links,
)
from fr.forge_body import escape_hidden

if TYPE_CHECKING:
    from fr.placement.merged import MergedPrs


@dataclass(frozen=True)
class ValidationIssue:
    """One problem with one artifact. `str()` names the file first."""

    kind: str
    path: Path
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"

    def rendered(self, repo_root: Path) -> str:
        """Repo-relative rendering, for CLI output: what a file says is shown escaped."""
        try:
            rel: Path | str = self.path.relative_to(repo_root)
        except ValueError:  # pragma: no cover — every artifact is under the root
            rel = self.path
        return escape_hidden(f"{rel}: {self.message}", keep=frozenset({"\n", "\t"}))


@dataclass(frozen=True)
class ValidationReport:
    issues: tuple[ValidationIssue, ...]
    checked: int
    """How many artifact files were looked at — 0 issues over 0 files is not a
    pass anyone should celebrate, so the count is reported too."""
    migratable: tuple[ValidationIssue, ...] = ()
    """With `allow_migratable` (wave-merge-queue R21): the stale artifacts a registered
    migration moves, which pass. Informational: `ok` does not read them."""
    in_flight: tuple[ValidationIssue, ...] = ()
    """Files stamped newer than this fr that belong to a feature positively in flight
    (`fr.artifacts.inflight`): its branch moves the kind's version and is not merged, so
    this fr cannot judge them yet. They pass and are listed; `ok` does not read them."""

    @property
    def ok(self) -> bool:
        return not self.issues


class Migratable:
    """Whether a stale artifact is one a registered migration moves (R21): a chain reaches the
    kind's current version from its stamp, and the migration does not refuse it. The refusal is
    found by trying it, lazily, and only when some artifact is stale. Under `repo` every
    migration runs once on a scratch copy of the checkout (never the checkout itself), a
    refusal is keyed by the path relative to it, and any error trying them is a failure of
    every stale artifact, never a pass. Outside it a file is tried alone, in memory, as a
    reader of every feature does (`fr.artifacts.runner.migrate_text`): most are merged
    features', which nothing migrates on disk."""

    def __init__(self, repo_root: Path, *, alone: bool = False) -> None:
        self.repo_root = repo_root
        self._alone = alone
        """Each file is tried alone, whatever the placement: what is judged is a copy of one."""
        self._refused: dict[Path, str] | None = None
        self._broken: str | None = None
        self._root: Path | None = None

    def verdict(self, kind: ArtifactKind, path: Path, version: int) -> str | None:
        """None when *path* is migratable, else why it is not."""
        from fr.artifacts.runner import MIGRATIONS, MigrationChainError

        try:
            MIGRATIONS.chain(kind.name, version)
        except MigrationChainError as e:
            return (f"stale and no registered migration reaches version {kind.current_version} "
                    f"from version {version}: {e}")  # fmt: skip
        if self._alone or not layout_for(self.repo_root, read_only=True).archives:
            return self._in_memory(kind, path)
        refused = self._run()
        if self._broken is not None or self._root is None:
            return f"stale and its migration cannot be tried: {self._broken}"
        try:
            rel = path.resolve().relative_to(self._root.resolve())
        except ValueError:
            return f"stale and its migration cannot be tried: {path} is outside {self._root}"
        why = refused.get(rel)
        return None if why is None else f"stale and its migration refuses it: {why}"

    def _in_memory(self, kind: ArtifactKind, path: Path) -> str | None:
        from fr.artifacts.runner import migrate_text

        try:
            migrate_text(kind.name, path.read_text(encoding="utf-8"), suffix=path.suffix)
        except Exception as e:  # noqa: BLE001 — as above: what cannot be tried does not pass
            return f"stale and its migration refuses it: {e}"
        return None

    def _run(self) -> dict[Path, str]:
        if self._refused is not None:
            return self._refused
        from fr.artifacts.runner import run_migrations

        refused: dict[Path, str] = {}
        try:
            self._root = self.repo_root
            with tempfile.TemporaryDirectory(prefix="fr-validate-migratable-") as tmp:
                copy = Path(tmp) / "tree"
                shutil.copytree(
                    self._root, copy, symlinks=True, ignore=shutil.ignore_patterns(*_NOT_COPIED)
                )
                report = run_migrations(copy, dry_run=False)
                for failure in report.failed:
                    refused[failure.path.relative_to(copy)] = failure.error
        except Exception as e:  # noqa: BLE001 — a trial that cannot run is a failure, not a pass
            self._broken = f"{type(e).__name__}: {e}"
        self._refused = refused
        return refused


_NOT_COPIED = (".git", ".fr-isolation", ".venv", "node_modules", "__pycache__", ".mypy_cache",
               ".pytest_cache", ".ruff_cache", ".tox")  # fmt: skip


IN_FLIGHT_NEWER = "newer, unmerged"
"""Leads the message of a file `ValidationReport.in_flight` lists."""


def validate_artifact(
    kind: ArtifactKind,
    path: Path,
    *,
    migratable: Migratable | None = None,
    in_flight: Callable[[Path], InFlight | Doubt] | None = None,
    repair_hint: Callable[[Path], str] | None = None,
) -> tuple[ValidationIssue, ...]:
    """Stamp then structure for one artifact. Empty tuple means valid. With *migratable*, a
    stale artifact a registered migration moves is reported as a `ValidationIssue` whose
    message starts `stale, migratable` (the caller files it apart from the failures)."""
    from fr import __version__

    def issue(message: str) -> tuple[ValidationIssue, ...]:
        return (ValidationIssue(kind=kind.name, path=path, message=message),)

    if kind.retired:
        return issue(
            f"retired kind: run fr migrate artifacts --yes (no fr reads {kind.locator} any more)"
        )
    try:
        version = kind.read_version(path)
    except ArtifactStampError as e:
        return issue(f"unreadable {kind.name} version stamp ({kind.stamp}): {e}")
    except UnicodeDecodeError as e:
        return issue(f"is not valid UTF-8 and cannot be read: {e}")
    except OSError as e:
        return issue(f"cannot be read: {e}")

    if version > kind.current_version:
        flying = in_flight(path) if in_flight is not None else None
        if isinstance(flying, InFlight):
            return issue(
                f"{IN_FLIGHT_NEWER}: written for {kind.name} artifact version {version}, this "
                f"fr reads up to {kind.current_version}; feature {flying.feature} "
                f"({flying.branch}) is in flight, so it is not judged until it merges"
            )
        return issue(
            f"written for {kind.name} artifact version {version}, but fr {__version__} "
            f"only understands up to version {kind.current_version} — upgrade fr "
            f"(artifacts are never downgraded)"
            + (f"; not excused as in flight: {flying.why}" if flying is not None else "")
        )
    if version < kind.current_version:
        if migratable is not None:
            why = migratable.verdict(kind, path, version)
            if why is not None:
                return issue(why)
        hint = repair_hint(path) if repair_hint else "run `fr migrate artifacts --yes`"
        if migratable is not None:
            return issue(
                f"stale, migratable: written for {kind.name} artifact version {version}, this "
                f"fr writes version {kind.current_version}; {hint}"
            )
        return issue(
            f"stale: written for {kind.name} artifact version {version} (stamp: "
            f"{kind.stamp}; an absent one reads as 1), this fr writes "
            f"version {kind.current_version} — {hint}"
        )

    return _structure_issues(kind, path)


def _structure_issues(kind: ArtifactKind, path: Path) -> tuple[ValidationIssue, ...]:
    try:
        problems = kind.validate(path)
    except UnicodeDecodeError as e:
        problems = [f"is not valid UTF-8 and cannot be read: {e}"]
    except OSError as e:
        problems = [f"cannot be read: {e}"]
    return tuple(
        ValidationIssue(kind=kind.name, path=path, message=message) for message in problems
    )


WORKFLOWS_REL = Path(repo_rel("workflow"))
WORKFLOW_LABEL = "workflow"
"""Label for a repo-authored shape's findings. NOT a registered artifact kind —
see the module docstring."""


def _fetched_config_issues(
    repo_root: Path, kinds: Sequence[ArtifactKind], *, shapes: bool
) -> tuple[int, list[ValidationIssue]]:
    """How many files the fetched configuration branch holds, and what is wrong with them, where
    the clone has no checkout of it (a fresh clone, CI): the locators find nothing there, which
    is not "no configuration" (gh#2197). *shapes*: the workflow shapes' own check too."""
    from fr.config import degraded
    from fr.config.migrate import fetched_files
    from fr.config.space import SPACE_DIR, config_space
    from fr.settings import SettingsError

    space = config_space(repo_root)
    if space.checked_out or degraded.lacks_configuration(space):
        return 0, []
    checked, out = 0, []
    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp).resolve()
        try:
            space.snapshot(top)
            _with_origin_of(repo_root, top)
        except SettingsError as exc:
            degraded._say(f"the repo's configuration was not validated: {exc}")
            return 0, []
        found: list[ValidationIssue] = []
        for kind in kinds:
            paths, stamped = fetched_files(kind.name, top / SPACE_DIR)
            for path in paths:
                judge = validate_artifact if stamped else _structure_issues
                found.extend(judge(kind, path))
            checked += len(paths)
        if shapes:
            found.extend(_shape_issues(top / SPACE_DIR / "workflows", repo_root))
        for issue in found:
            name = space.tree_path(issue.path.relative_to(top / SPACE_DIR).as_posix())
            shown = f"{space.ref}:{name}"
            message = issue.message.replace(str(issue.path), shown)
            out.append(ValidationIssue(issue.kind, Path(shown), message))
    return checked, out


def _with_origin_of(repo_root: Path, top: Path) -> None:
    """Make *top* a repository with *repo_root*'s origin: a profiles file that declares no forge
    is judged against the origin's. The URL is there to be read, so without its credentials."""
    from fr._hosts import redact_url
    from fr.git import git_answer

    origin = git_answer(repo_root, "remote", "get-url", "origin")
    if origin.returncode == 0:
        git_answer(top, "init", "-q")
        git_answer(top, "remote", "add", "origin", redact_url(origin.stdout.strip()))


def _workflow_issues(repo_root: Path) -> list[ValidationIssue]:
    from fr.workflow.resolve import repo_workflows_dir

    return _shape_issues(repo_workflows_dir(repo_root), repo_root)


def _shape_issues(directory: Path, repo_root: Path) -> list[ValidationIssue]:
    from fr.workflow.check import check_workflow
    from fr.workflow.model import WorkflowError, parse_manifest

    out: list[ValidationIssue] = []
    for path in sorted(directory.glob("*.yaml")):
        if not path.is_file():
            continue
        try:
            manifest = parse_manifest(path.read_text())
        except (WorkflowError, OSError, UnicodeDecodeError) as e:
            out.append(ValidationIssue(kind=WORKFLOW_LABEL, path=path, message=str(e)))
            continue
        out.extend(
            ValidationIssue(kind=WORKFLOW_LABEL, path=path, message=message)
            for message in check_workflow(manifest, repo_root)
        )
    return out


RECORD_KIND = "record"
FEATURE_LABEL = "feature"


def _linked_feature_issues(repo_root: Path) -> list[ValidationIssue]:
    """A feature directory that is a link out of the features directory: readers leave it
    out, and this names it (the placement branch is pushed by others), as it names every other
    link there: nothing at or below one is judged."""
    layout = layout_for(repo_root, read_only=True)
    outside = set(layout.linked_out().values())
    nested = [
        ValidationIssue(
            kind=FEATURE_LABEL,
            path=path,
            message="is a link: fr reads and writes nothing through one on the placement branch, "
            "so remove it",
        )
        for path in placement_links(repo_root)
        if path not in outside
    ]
    return nested + [
        ValidationIssue(
            kind=FEATURE_LABEL,
            path=path,
            message="is a link out of the features directory: fr uses nothing through it",
        )
        for path in layout.linked_out().values()
    ]


def _stray_file_issues(repo_root: Path) -> list[ValidationIssue]:
    """A file of the pushed branch that is in a feature's directory and is no file of a feature
    (spec 2026-12-12-fr-branch-layout R3): readers leave it out, and this names it."""
    from fr.artifacts.clean_layout import CleanLayout
    from fr.settings import SettingsError

    layout = layout_for(repo_root, read_only=True)
    if not isinstance(layout, CleanLayout):
        return []
    try:
        strays, links = layout.stray_files(), set(layout.links())
    except SettingsError as e:
        message = f"cannot tell whether a feature holds a file that is not its own: {e}"
        return [ValidationIssue(kind=FEATURE_LABEL, path=layout.root, message=message)]
    return [
        ValidationIssue(
            kind=FEATURE_LABEL,
            path=layout.top / rel,
            message="is no file of a feature: fr reads nothing from it, so remove it",
        )
        for rel in strays
        if layout.top / rel not in links  # named as a link
    ]


def _records_alone_issues(repo_root: Path) -> list[ValidationIssue]:
    """A directory that holds what was recorded after a merge and no feature (gh#2214): the
    feature that merged never sees those records."""
    from fr.artifacts.clean_layout import CleanLayout

    layout = layout_for(repo_root, read_only=True)
    if not isinstance(layout, CleanLayout):
        return []
    entries = layout.index.entries
    out = []
    for fid in sorted(layout.records_alone):
        alike = [e.rel for e in entries.values() if e.name == entries[fid].name and e.file]
        out.append(
            ValidationIssue(
                kind=FEATURE_LABEL,
                path=layout.place(fid),
                message="holds only what was recorded after a merge, and no feature: move its "
                "files to the after-merge/ of the feature that merged"
                + (f" ({' or '.join(alike)}?)" if alike else "")
                + ", then commit and push the placement branch",
            )
        )
    return out


def _frozen_issues(repo_root: Path) -> list[ValidationIssue]:
    """The files of a merged feature that are not as they were at its merge (spec
    2026-12-12-fr-branch-layout R5): what comes after a merge is in `after-merge/`."""
    from fr.artifacts.clean_layout import CleanLayout
    from fr.placement.frozen import changed
    from fr.settings import SettingsError

    layout = layout_for(repo_root, read_only=True)
    if not isinstance(layout, CleanLayout):
        return []
    try:
        found = changed(layout, repo_root)
    except SettingsError as e:
        message = f"cannot tell whether a merged feature's files changed after its merge: {e}"
        return [ValidationIssue(kind=FEATURE_LABEL, path=layout.root, message=message)]
    return [
        ValidationIssue(
            kind=FEATURE_LABEL,
            path=layout.place(fid),
            message=f"has merged, and {', '.join(files)} {'is' if len(files) == 1 else 'are'} not "
            "as at its merge: what is recorded after a merge goes in after-merge/",
        )
        if not untold
        else ValidationIssue(kind=FEATURE_LABEL, path=layout.place(fid), message=files[0])
        for fid, (files, untold) in found.items()
    ]


def _records_dir_issues(repo_root: Path) -> list[ValidationIssue]:
    """Anything in a `<run>.records/` dir that is neither a step record
    (`*.yaml`, validated above as the `record` kind) nor fr's own `pr-body.md`
    render (gh#638). The locator only matches `*.yaml`, so a suite log an agent
    parked there was invisible here, got committed, and reached `main`: the
    dir is fr's, and fr empties it, but only of what it put there."""
    from fr.record.pr_body import PR_BODY_NAME
    from fr.settings import SettingsError

    out: list[ValidationIssue] = []
    layout = layout_for(repo_root, read_only=True)
    # a feature-less space (CI's artifact branch, no worktree) holds every feature's runs
    ids = [f.id for f in layout.features()] if layout.own is None else [layout.own]
    homes: list[Path] = []
    for fid in ids:
        try:
            homes += layout.held("records", feature=fid).values()
        except SettingsError as e:
            if not any(str(link) in str(e) for link in placement_links(repo_root)):
                raise  # a link is named by `_linked_feature_issues`, and is no reason to stop
    for home in sorted(homes):
        if not home.is_dir():
            continue
        for path in sorted(home.iterdir()):
            if path.suffix == ".yaml" or path.name == PR_BODY_NAME:
                continue
            out.append(
                ValidationIssue(
                    kind=RECORD_KIND,
                    path=path,
                    message=(
                        "is not a step record: a run's records dir holds step records "
                        "only, and fr empties it — keep evidence logs out of the repo"
                    ),
                )
            )
    return out


AGENTS_KIND = "agents"


def _agents_set_issues(repo_root: Path) -> list[ValidationIssue]:
    """The `agents` kind is a pair (spec 2026-10-07-cloud-triage §H): a repo that
    carries one of fr's two agents and not the other cannot run fr-goal from a
    cloud session, and the per-file validator never sees the absent one. A repo
    with neither has not opted in, and is not reported."""
    from fr.agents import AGENT_NAMES, agent_path

    present = [n for n in AGENT_NAMES if agent_path(repo_root, n).exists()]
    if not present:
        return []
    return [
        ValidationIssue(
            kind=AGENTS_KIND,
            path=agent_path(repo_root, name),
            message=(
                f"missing: the repo carries {', '.join(f'{p}.md' for p in present)} but not "
                f"this one — run `fr init agents` to render both"
            ),
        )
        for name in AGENT_NAMES
        if name not in present
    ]


STALE_MIGRATABLE = "stale, migratable"


def _old_root_issue(repo_root: Path, allow_migratable: bool) -> ValidationIssue | None:
    """A tree whose own artifacts are still below the old root is stale (spec
    2026-12-09-quiet-cutover R48), whatever their stamps: the root rename moves it."""
    from fr.artifacts import root_rename
    from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT

    if not root_rename.is_pending(repo_root):
        return None
    head = STALE_MIGRATABLE if allow_migratable else "stale"
    return ValidationIssue(
        kind=root_rename.ACTION_KIND,
        path=Path(repo_root) / OLD_ARTIFACT_ROOT,
        message=f"{head}: below the old artifact root; `fr migrate artifacts --yes` renames "
        f"it to {ARTIFACT_ROOT}",
    )


def _in_flight(repo_root: Path, path: Path, forge: MergedPrs | None = None) -> InFlight | Doubt:
    """`fr.artifacts.inflight.in_flight`, where an error judging it is no excuse: the file
    stays a failure, and the failure says the judgement failed and why."""
    from fr.artifacts.inflight import in_flight

    try:
        return in_flight(repo_root, path, forge=forge)
    except Exception as e:  # noqa: BLE001 - unknown is strict, and says so
        return Doubt(f"the in-flight judgement failed ({type(e).__name__}: {e})")


def _repair_hints(repo_root: Path) -> Callable[[Path], str]:
    """Validation sees every feature; migration only writes the caller's unmerged one."""
    from fr.artifacts.layout import Layout
    from fr.placement.merged import merged_features
    from fr.settings import SettingsError

    @cache
    def layout() -> Layout:
        return layout_for(repo_root, read_only=True)

    @cache
    def owners() -> dict[str, str]:
        here = layout()
        try:
            frozen = {f.feature for f in merged_features(here, repo_root).features}
        except SettingsError as e:  # a linked merge record, which is named on its own
            return {f.id: f"whose it is cannot be told: {e}" for f in here.features()}
        hints = {}
        for feature in here.features():
            if feature.id in frozen or feature.records is not None:
                hints[feature.id] = "merged feature, frozen; do not rewrite it"
            elif feature.branch:
                hints[feature.id] = (
                    f"run in feature {feature.id}'s workspace: "
                    f"`fr isolation exec --branch {shlex.quote(feature.branch)} "
                    "-- fr migrate artifacts --yes`"
                )
        return hints

    def hint(path: Path) -> str:
        home = layout().home_of(path)
        if home is None:
            return "run `fr migrate artifacts --yes`"
        return owners().get(home.feature, f"cannot identify a workspace for {home.feature}")

    return hint


def validate_repo(
    repo_root: Path,
    *,
    kind_name: str | None = None,
    allow_migratable: bool = False,
    forge: MergedPrs | None = None,
) -> ValidationReport:
    """Validate every live artifact under `repo_root` (or just one kind's).

    With *allow_migratable* (wave-merge-queue R21) a stale artifact a registered migration
    moves passes and is listed in `ValidationReport.migratable`; one whose migration refuses
    it, that no migration reaches, or that is newer than this fr still fails.

    Raises `UnknownArtifactKindError` for an unregistered `kind_name` — a typo
    must not silently validate nothing and report success.
    """
    kinds = [artifact_kind(kind_name)] if kind_name is not None else list(ARTIFACT_KINDS.values())
    issues: list[ValidationIssue] = []
    passed: list[ValidationIssue] = []
    migratable = Migratable(repo_root) if allow_migratable else None
    flying = partial(_in_flight, repo_root, forge=forge)
    repair_hint = _repair_hints(repo_root)
    flown: list[ValidationIssue] = []
    checked = 0
    for kind in kinds:
        # A locator hit that is NOT a file is a real finding, and
        # `iter_paths_of` filters it out (it must — the migration runner cannot
        # rewrite a directory). Reporting it here is the difference between
        # "your `_meta.yaml` is a directory" and silence.
        for match in sorted(repo_root.glob(kind.locator)):
            if kind.owns is not None and not kind.owns(match):
                continue
            if match.is_dir():
                issues.append(
                    ValidationIssue(
                        kind=kind.name,
                        path=match,
                        message=f"is a directory, but {kind.name} artifacts are files",
                    )
                )
        # Deduplicated by RESOLVED path: a symlinked artifact is followed (its
        # target is the real content), but validating the same target twice
        # would report every problem twice.
        seen: set[Path] = set()
        for path in iter_paths_of(repo_root, kind):
            try:
                real = path.resolve()
            except OSError:  # pragma: no cover — a broken symlink loop
                real = path
            if real in seen:
                continue
            seen.add(real)
            checked += 1
            for found in validate_artifact(
                kind, path, migratable=migratable, in_flight=flying, repair_hint=repair_hint
            ):
                if found.message.startswith(IN_FLIGHT_NEWER):
                    flown.append(found)
                else:
                    (passed if found.message.startswith(STALE_MIGRATABLE) else issues).append(found)
    fetched, wrong = _fetched_config_issues(repo_root, kinds, shapes=kind_name is None)
    checked += fetched
    issues.extend(wrong)
    if kind_name in (None, RECORD_KIND):
        issues.extend(_records_dir_issues(repo_root))
    if any(kind.clean for kind in kinds):  # it lives on the placement branch
        issues.extend(_linked_feature_issues(repo_root))
    if kind_name in (None, FEATURE_LABEL):
        issues.extend(_stray_file_issues(repo_root))
        issues.extend(_records_alone_issues(repo_root))
        issues.extend(_frozen_issues(repo_root))
    if kind_name in (None, AGENTS_KIND):
        issues.extend(_agents_set_issues(repo_root))
    if kind_name is None:
        issues.extend(_workflow_issues(repo_root))
        old_root = _old_root_issue(repo_root, allow_migratable)
        if old_root is not None:
            (passed if old_root.message.startswith(STALE_MIGRATABLE) else issues).append(old_root)
    return ValidationReport(
        issues=tuple(issues), checked=checked, migratable=tuple(passed), in_flight=tuple(flown)
    )


__all__ = [
    "UnknownArtifactKindError",
    "ValidationIssue",
    "ValidationReport",
    "validate_artifact",
    "validate_repo",
]
