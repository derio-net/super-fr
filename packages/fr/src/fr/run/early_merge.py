"""Administrative closure, never a successful delivery (#2124).

An independent item in the append-only merge ledger, like a late head. It is not a
`merged:` record (so cannot change which merge, archive or close-out counts), and
is never read by run resolution, gate or evidence code.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

from fr.artifacts.layout import Layout, names_run
from fr.placement.merged import CacheRecord, MergedFeature, MergedView
from fr.placement.view import placement_view
from fr.run.model import RunState, RunStateError, parse_run_state, validate_run_id
from fr.run.provenance import gate_unobserved
from fr.run.steps import resolve_manifest_for_state
from fr.run.units import unit_states
from fr.settings import SettingsError
from fr.workflow.model import WorkflowError


@dataclass(frozen=True)
class Closure:
    feature: str
    branch: str
    landing: str
    run: str
    cursor_sha256: str

    def item(self) -> dict[str, dict[str, str]]:
        return {"merged_before_deliver": asdict(self)}

    def recorded(self, text: str | None) -> bool:
        try:
            entries = yaml.safe_load(text or "")
        except yaml.YAMLError as exc:
            raise SettingsError(f"cannot read merge records of {self.feature}: {exc}") from exc
        if entries is not None and not isinstance(entries, list):
            raise SettingsError(f"merge records of {self.feature} are not a list")
        return self.item() in (entries or [])

    def notice(self) -> str:
        return (
            f"run {self.run}: merged at {self.landing[:12]} before deliver resolved; "
            "delivery not verified. No test, review, gate or feature close-out credit."
        )


def _prerequisites(root: Path, state: RunState) -> None:
    try:
        validate_run_id(state.run)
        manifest = resolve_manifest_for_state(root, state)
    except (RunStateError, WorkflowError) as exc:
        raise SettingsError(f"cannot establish prerequisites for {state.run}: {exc}") from exc
    last = manifest.steps[-1]
    if last.id != "deliver" or last.kind != "agent" or last.for_each or last.gate:
        raise SettingsError(f"{state.run}: deliver is not a final ungated agent step")
    if state.steps["deliver"].state not in ("pending", "running"):
        raise SettingsError(f"{state.run}: deliver is not pending or running")
    for step in manifest.steps[:-1]:
        record = state.steps[step.id]
        if record.state != "done" or any(
            value not in ("done", "manual") for value in unit_states(record).values()
        ):
            raise SettingsError(f"{state.run}: prerequisite {step.id} is unfinished")
        if step.gate and (record.answered_by != "operator" or gate_unobserved(record)):
            raise SettingsError(f"{state.run}: no observed operator answer for {step.id}")


def closure(
    root: Path,
    layout: Layout,
    merges: MergedView,
    feature: MergedFeature,
    served: str,
    *,
    writing: bool = False,
) -> tuple[Closure, bool] | None:
    """The note archive may write and whether it exists. Reads count only pushed notes;
    archive also recognises its own local commit so a refused push can be retried.
    A live ref or a cache hit alone does not tie this particular run to a landing.
    """
    fid = feature.feature
    path = layout.path("run", served, feature=fid)
    try:
        raw = path.read_bytes()
        text = raw.decode()
        state = parse_run_state(text)
    except (OSError, UnicodeError, RunStateError) as exc:
        raise SettingsError(f"cannot read run {served}: {exc}") from exc
    deliver = state.steps.get("deliver")
    if state.cursor != "deliver" or deliver is None or deliver.state == "done":
        return None
    _prerequisites(root, state)
    branch = state.branch
    default = (merges.ref or "").removeprefix("refs/remotes/").partition("/")[2]
    if feature.branch != branch or (state.base_branch and state.base_branch != default):
        raise SettingsError(f"{served}: branch or merge target does not match the landing")
    frozen, why = layout.frozen_commit(feature, "run")
    if not frozen:
        raise SettingsError(f"{served}: cannot establish the frozen cursor: {why}")
    view = placement_view(root).of_feature(fid)
    for commit in (frozen, None):
        at = view.layout(commit)
        entry = at.index.entries.get(fid)
        owner = entry.file if entry else None
        if (
            not owner
            or owner.branch != branch
            or owner.fork
            or not owner.heads
            or not names_run(at, served, state.run, feature=fid)
            or view.show("run", f"{served}.yaml", branch=branch, commit=commit) != text
        ):
            raise SettingsError(f"{served}: feature or cursor differs from the frozen, pushed run")
        head = owner.heads[-1]
        # For a squash/rebase use only the PR corroborated by this very head. For a
        # git merge the final recorded head itself must have entered at this landing.
        proof = CacheRecord(feature.sha, head, feature.pr)
        if (
            head not in feature.heads
            or merges.landed(owner.base, [head], [proof]) != feature.position
            or (feature.pr and state.pr and state.pr.rstrip("/").split("/")[-1] != str(feature.pr))
        ):
            raise SettingsError(f"{served}: the recorded product head or PR did not land here")
    if not names_run(layout, served, state.run, feature=fid):
        raise SettingsError(f"{served}: cursor names another run")
    note = Closure(fid, branch, feature.sha, state.run, hashlib.sha256(raw).hexdigest())
    records = view.merge_records(branch=branch)
    if writing:
        local = layout.after_merge(fid, "merged")
        records = local.read_text() if local.is_file() else None
    return note, feature.cached and note.recorded(records)
