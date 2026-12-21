"""Administrative closure, never a successful delivery (#2124).

An independent item in the merge ledger, not a `merged:` record. Not read by run
resolution, gate or evidence code. The placement is not a trusted proof of delivery.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from functools import cached_property
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from fr import _hosts
from fr.artifacts.feature_kind import FeatureFileError, parse_feature
from fr.artifacts.layout import Layout, names_run
from fr.artifacts.view import _cat_each
from fr.journal.model import JournalParseError, parse_journal
from fr.parser import PlanSchemaError, parse_folder
from fr.placement.merged import MergedFeature, MergedPrs, MergedView, parse_cache
from fr.placement.view import placement_view
from fr.run.adopt import _pr_repo
from fr.run.model import RunState, RunStateError, parse_run_state, validate_run_id
from fr.run.provenance import gate_unobserved
from fr.run.steps import (
    StepDriftError,
    emitted_plan,
    expected_group_items,
    manual_items,
    resolve_manifest_for_state,
)
from fr.run.units import open_attempt, unit_states
from fr.settings import SettingsError
from fr.workflow.model import WorkflowError
from fr.yamlio import StrictLoader


@dataclass(frozen=True)
class Closure:
    feature: str
    branch: str
    landing: str
    run: str
    cursor_sha256: str
    # Non-ancestor landings need the exact tuple archive checked with the forge.
    head: str | None = None
    pr: int | None = None

    def item(self) -> dict[str, dict[str, object]]:
        return {"merged_before_deliver": {k: v for k, v in asdict(self).items() if v is not None}}

    def notice(self) -> str:
        return (
            f"run {self.run}: merged at {self.landing[:12]} before deliver resolved; "
            "delivery not verified. No test, review, gate or feature close-out credit."
        )


def ledger(text: str | None) -> list[object]:
    try:
        entries = yaml.load(text or "", Loader=StrictLoader)
    except yaml.YAMLError as exc:
        raise SettingsError(f"cannot read merge records: {exc}") from exc
    if entries is not None and not isinstance(entries, list):
        raise SettingsError("merge records are not a list")
    return entries or []


def archive_target(layout: Layout, note: Closure) -> str:
    """Never direct an operator to the newer use of an old branch name."""
    if layout.feature_of_branch(note.branch) == note.feature:
        return note.branch
    if layout.feature_of_branch(note.feature) is None:
        return note.feature
    raise SettingsError(f"{note.feature}: ambiguous archive target after branch reuse")


class Snapshots:
    """The same frozen and pushed files for a single pickup or a whole status sweep."""

    def __init__(self, root: Path, layout: Layout, features: Iterable[MergedFeature]):
        self.root = root
        self.layout = layout
        self.pushed = placement_view(root).layout()
        assert self.pushed.pushed is not None
        self.tip = self.pushed.pushed[1]
        self.frozen = layout.frozen_commits(features, "run")
        self.files = layout.files(
            (fid, at, kind)
            for fid, (commit, _) in self.frozen.items()
            if commit
            for at, kind in ((commit, "feature"), (commit, "run"), (self.tip, "run"))
        )
        # Layout.files gives normalized text. Compare the actual git blobs, including
        # trailing whitespace and a missing final newline, in one batch (#2124).
        prefix = self.pushed.pushed_base
        exact = {
            (at, f"{prefix}/{name}" if prefix else name): name
            for (_, at, kind), files in self.files.items()
            if kind == "run" and isinstance(files, dict)
            for name in files
        }
        raw = _cat_each(self.pushed.pushed[0], list(exact))
        self.blobs = {(at, exact[at, path]): text for (at, path), text in raw.items()}

    def check_cursors(self, fid: str, paths: Iterable[Path]) -> None:
        here = {self.layout.name_of(path) for path in paths}
        frozen, _ = self.frozen[fid]
        if not frozen and not here:
            return
        if not frozen or any(set(self.read(fid, "run", at)) != here for at in (frozen, self.tip)):
            raise SettingsError(f"{fid}: run set differs from the frozen or pushed feature")

    @cached_property
    def origin(self) -> tuple[str | None, str | None]:
        return _hosts.origin_hostname(self.root), _hosts.origin_slug(self.root)

    def read(self, fid: str, kind: str, commit: str) -> dict[str, str]:
        want = (fid, commit, kind)
        if want not in self.files:
            self.files.update(self.layout.files([want]))
        files = self.files[want]
        if not isinstance(files, dict):
            raise files
        return files

    def decision(self, fid: str, frozen: str, state: RunState, step: str) -> bool:
        """The recorded --no-questions alternative, not an operator answer."""
        spec = (state.steps[step].emitted or {}).get("spec") or next(
            (s.emitted["spec"] for s in state.steps.values() if s.emitted and "spec" in s.emitted),
            None,
        )
        if not spec or not spec.endswith(".md"):
            return False
        path = self.layout.emitted(spec, feature=fid)
        if path != self.layout.path("spec", fid, feature=fid):
            return False
        for at in (frozen, self.tip):
            if self.layout.name_of(path) not in self.read(fid, "spec", at):
                return False
            files = self.read(fid, "journal-specs", at)
            try:
                entries = [
                    e
                    for text in files.values()
                    for e in parse_journal(text)
                    if e.id == f"gate-no-questions-{step}"
                ]
            except JournalParseError:
                return False
            if len(entries) != 1:
                return False
            entry = entries[0]
            if entry.kind != "decision" or entry.scope != "spec" or not entry.body.strip():
                return False
            if at == frozen:
                reason = entry.body
            elif entry.body != reason:
                return False
        return True

    def phases(self, fid: str, frozen: str, state: RunState) -> tuple[list[int], list[int]]:
        """Only the committed plan can establish which phase reviews the run owed."""
        rel = emitted_plan(state)
        if not rel:
            raise SettingsError(f"{state.run}: no plan for grouped prerequisites")
        directory = self.layout.emitted(rel, feature=fid)
        prefix = self.layout.name_of(directory) + "/"

        def contents(at: str) -> dict[str, str]:
            return {
                name.removeprefix(prefix): text
                for name, text in self.read(fid, "plan", at).items()
                if name.startswith(prefix)
            }

        files = contents(frozen)
        if files != contents(self.tip):
            raise SettingsError(f"{state.run}: pushed plan differs from the frozen plan")
        try:
            plan = parse_folder(directory, files=files, cross_feature=True)
        except PlanSchemaError as exc:
            raise SettingsError(f"{state.run}: cannot establish phases: {exc}") from exc
        agentic: list[int] = []
        manual: list[int] = []
        for doc in plan.phases:
            (manual if doc.phase.tag == "manual" else agentic).append(doc.phase.number)
        return agentic, manual

    def prerequisites(self, fid: str, frozen: str, state: RunState) -> None:
        try:
            validate_run_id(state.run)
            # Retiring a merged run delivers nothing, so R9a's declaration gate
            # on an unfinished legacy debug deliver does not apply here.
            manifest = resolve_manifest_for_state(self.root, state, reconciling=True)
        except StepDriftError as exc:
            raise SettingsError(f"{state.run}: frozen steps do not match {state.workflow}") from exc
        except (RunStateError, WorkflowError) as exc:
            raise SettingsError(f"cannot establish prerequisites for {state.run}: {exc}") from exc
        last = manifest.steps[-1]
        if last.id != "deliver" or last.kind != "agent" or last.for_each or last.gate:
            raise SettingsError(f"{state.run}: deliver is not a final ungated agent step")
        if state.steps["deliver"].state not in ("pending", "running"):
            raise SettingsError(f"{state.run}: deliver is not pending or running")
        for step in manifest.steps[:-1]:
            record = state.steps[step.id]
            units = unit_states(record)
            if (
                record.state != "done"
                or any(open_attempt(record, k) for k in record.units or {})
                or any(value not in ("done", "manual") for value in units.values())
            ):
                raise SettingsError(f"{state.run}: prerequisite {step.id} is unfinished")
            if step.for_each:
                phases, manual = self.phases(fid, frozen, state)
                keys = (
                    expected_group_items(step, phases)
                    if step.steps
                    else [f"phase/{n}" for n in phases]
                )
                expected = dict.fromkeys(keys, "done") | manual_items(manual)
                if not expected or units != expected or set(record.units or {}) != set(expected):
                    raise SettingsError(f"{state.run}: incomplete members of {step.id}")
            if step.gate and (
                gate_unobserved(record)
                or not (
                    record.answered_by == "operator"
                    or (
                        record.answered_by == "agent" and self.decision(fid, frozen, state, step.id)
                    )
                )
            ):
                raise SettingsError(f"{state.run}: no recorded gate decision for {step.id}")

    def closure(
        self,
        merges: MergedView,
        feature: MergedFeature,
        served: str,
        *,
        writing: bool = False,
        forge: MergedPrs | None = None,
    ) -> tuple[Closure, bool] | None:
        fid = feature.feature
        path = self.layout.path("run", served, feature=fid)
        name = self.layout.name_of(path)
        try:
            raw = path.read_bytes()
            text = raw.decode()
            state = parse_run_state(text)
        except (OSError, UnicodeError, RunStateError) as exc:
            raise SettingsError(f"cannot read run {served}: {exc}") from exc
        frozen, why = self.frozen[fid]
        if not frozen:
            raise SettingsError(f"{served}: cannot establish the frozen cursor: {why}")
        for at in (frozen, self.tip):
            if self.blobs.get((at, name)) != text:
                raise SettingsError(f"{served}: cursor differs from the frozen, pushed run")
        deliver = state.steps.get("deliver")
        if state.cursor == "deliver" and deliver is None:
            raise SettingsError(f"{served}: frozen cursor is missing its deliver step")
        if state.cursor != "deliver" or deliver is None or deliver.state == "done":
            return None
        self.prerequisites(fid, frozen, state)
        branch = state.branch
        default = (merges.ref or "").removeprefix("refs/remotes/").partition("/")[2]
        if feature.branch != branch or (state.base_branch and state.base_branch != default):
            raise SettingsError(f"{served}: branch or merge target does not match the landing")
        entry = self.pushed.index.entries.get(fid)
        try:
            owner = parse_feature(next(iter(self.read(fid, "feature", frozen).values()), ""))
        except FeatureFileError as exc:
            raise SettingsError(f"{served}: invalid frozen owner: {exc}") from exc
        if (
            not entry
            or not entry.file
            or owner.branch != branch
            or owner.fork
            or not owner.heads
            or owner != entry.file
            or not names_run(self.pushed, served, state.run, feature=fid)
            or not names_run(self.layout, served, state.run, feature=fid)
        ):
            raise SettingsError(f"{served}: feature or cursor differs from the frozen, pushed run")
        head = owner.heads[-1]
        if head not in feature.heads:
            raise SettingsError(f"{served}: the recorded product head did not land here")
        pushed = entry.records
        records = pushed
        if writing:
            local = self.layout.after_merge(fid, "merged")
            records = local.read_text() if local.is_file() else None
        cache = parse_cache(records or "")[0]
        last = cache[-1] if cache else None
        matching = bool(last and last.merged == feature.sha and not last.moved)
        prs = {r.pr for r in cache if r.merged == feature.sha and r.pr is not None}
        if feature.pr is not None:
            prs.add(feature.pr)
        if state.pr:
            try:
                host = urlsplit(state.pr).hostname
            except ValueError as exc:
                raise SettingsError(f"{served}: invalid PR URL") from exc
            repo = _pr_repo(state.pr)
            if not repo or self.origin != (host, repo):
                raise SettingsError(f"{served}: PR does not name this repository")
            prs.add(int(state.pr.rstrip("/").split("/")[-1]))
        if len(prs) > 1:
            raise SettingsError(f"{served}: conflicting PRs for the landing")
        if feature.how == "git":
            if merges.landed(owner.base, [head], ()) != feature.position:
                raise SettingsError(f"{served}: the recorded product head did not land here")
        else:
            if not feature.pr or feature.heads != (head,):
                raise SettingsError(f"{served}: missing merged PR identity")
            # A later close-out can omit the head and PR without cancelling the
            # earlier, corroborated tuple. A conflicting tuple never counts.
            proof = any(
                r.merged == feature.sha and r.head == head and r.pr == feature.pr for r in cache
            )
            if matching and (not proof or (last and last.head and last.head != head)):
                raise SettingsError(f"{served}: merge records do not establish this PR and head")
            if writing:
                try:
                    found = forge.merged_prs(branch) if forge else []
                except Exception as exc:
                    raise SettingsError(f"{served}: cannot confirm the merged PR") from exc
                if not any(
                    (p.number, p.head, p.merge_commit) == (feature.pr, head, feature.sha)
                    for p in found
                ):
                    raise SettingsError(f"{served}: forge did not confirm the PR, head and landing")
        note = Closure(
            fid,
            branch,
            feature.sha,
            state.run,
            hashlib.sha256(raw).hexdigest(),
            head if feature.pr else None,
            feature.pr,
        )
        # Repair a stale cache independently: never append the very same note again.
        exists = note.item() in ledger(records)
        return note, exists and (writing or matching)
