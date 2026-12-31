"""Where `fr ops` reads an op set and writes its evidence: a plan, or a planless debug run's
pinned declaration (spec 2026-12-batch-workflow-solo §D).

A plan source is what `fr ops` always read. A run source reads the `followup` the debug step
recorded and checks its pin on every call: the declaration's digest must be the one the run's
accepted `debug` step recorded, so a changed declaration at an unchanged head never runs. The
ops it loads and the trust tree it gives are parsed from the very text whose fingerprint was
checked against the pin (`declaration`), never from a second read of the file.
Its evidence is `op` entries in the run's own debug journal before the merge, and in that
journal's `after-merge/` part afterward, read in that order. A trust grant for it is keyed by
the run and holds the declaration's digest, so a grant for one declaration is never one for
another, and it lives outside the checkout like every grant.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fr.ops.load import OpSet
    from fr.run.model import RunState

SOURCE_KEY = "source:followup"
"""The fingerprint key of a run source's pinned declaration digest."""
RUN_KEY_PREFIX = "run--"
"""A run source's key in the operator's trust store: never a plan id (`--` is no plan id's)."""


class SourceError(ValueError):
    """The op source cannot be read, or its pin does not hold: nothing runs."""


@dataclass(frozen=True)
class OpsSource:
    """One op set's origin. *plan_dir* for a plan; *run*, *carrier*, *digest* and
    *declaration* (the text read and checked against the pin) for a run's declaration. *key*
    names its trust grant and its evidence journal header."""

    root: Path
    key: str
    plan_dir: Path | None = None
    run: RunState | None = None
    carrier: Path | None = None
    digest: str | None = None
    journal_name: str | None = None
    declaration: str | None = None

    @property
    def selector(self) -> str:
        """The option that names this source again, for a printed command."""
        if self.run is not None and self.plan_dir is None:
            return f"--run {self.run.run}"
        shown = self.plan_dir
        if shown is not None and shown.is_relative_to(self.root):
            shown = shown.relative_to(self.root)
        return f"--plan {shown}"

    def load(self, *, runbook: bool = False, ids: tuple[str, ...] = ()) -> OpSet:
        from fr.ops.load import OpSet, load_ops
        from fr.run.followup import parse_followup

        if self.plan_dir is not None:
            return load_ops(self.plan_dir, self.root, runbook=runbook, ids=ids)
        if runbook:
            raise SourceError("a runbook op's evidence needs a named plan: pass --plan <dir>")
        assert self.carrier is not None and self.declaration is not None
        self.check()
        loaded = parse_followup(self.declaration).loaded(self.carrier)
        return OpSet(tuple(lo for lo in loaded.ops if not ids or lo.op.id in ids))

    def check(self) -> None:
        """Raise `SourceError` unless the declaration on disk, and the text this source holds,
        are the one the run pinned."""
        from fr.run.followup import followup_digest

        if self.carrier is None:
            return
        if self.declaration is None or followup_digest(self.declaration) != self.digest:
            raise SourceError(f"{self.key}: the declaration held is not the pinned one")
        try:
            text = self.carrier.read_text()
        except OSError as exc:
            raise SourceError(f"{self.key}: the declaration cannot be read: {exc}") from exc
        if followup_digest(text) != self.digest:
            raise SourceError(
                f"run {self.run.run if self.run else '?'}: the followup changed since the run "
                "pinned it; review it again (fr run reshape --reopen-debug), nothing ran"
            )

    def fingerprint_extra(self) -> dict[str, str]:
        """What a grant for this source holds beside the ops: the pinned declaration."""
        return {SOURCE_KEY: self.digest} if self.digest is not None else {}

    def trust_tree(self) -> dict[str, str]:
        """The artifact files a trust tree adds beside HEAD (R16): the plan directory under
        quiet and stealth, the declaration of a run source wherever it is kept."""
        from fr.ops import trust
        from fr.run.followup import pinned_text

        if self.plan_dir is not None:
            return trust.artifact_tree(self.root, self.plan_dir)
        assert self.carrier is not None and self.declaration is not None
        self.check()
        # As pinned: the followup's stamp-only hop asks for no new grant.
        pinned = pinned_text(self.declaration).encode()
        out = {f"{trust.ARTIFACT_PREFIX}followup": trust._blob(pinned)}
        if trust._placement(self.root) is not None:
            config = trust._ops_config(self.root)
            if config is not None:
                out[f"{trust.ARTIFACT_PREFIX}{config[0]}"] = trust._blob(config[1])
        return dict(sorted(out.items()))

    def journals(self) -> list[Path] | None:
        """The files this source's evidence is read from, in order; None for a plan (the
        plan's own journal files, as `JournalEvidence` finds them)."""
        if self.journal_name is None:
            return None
        from fr.artifacts.layout import layout_for

        return layout_for(self.root, read_only=True).journal_parts(
            "journal-debug", self.journal_name
        )

    def journal(self) -> Path:
        """Where the next record goes: the plan's journal, or the run's debug journal before
        the merge and its `after-merge/` part after it."""
        from fr.ops.placement_writes import debug_ops_journal, ops_journal

        if self.journal_name is None:
            from fr.artifacts.paths import plan_id

            assert self.plan_dir is not None
            return ops_journal(self.root, plan_id(self.plan_dir))
        return debug_ops_journal(self.root, self.journal_name)


def plan_source(root: Path, plan_dir: Path) -> OpsSource:
    from fr.artifacts.paths import plan_id

    return OpsSource(root=root, key=plan_id(plan_dir), plan_dir=plan_dir)


def run_source(root: Path, run_id: str, *, state: RunState | None = None) -> OpsSource:
    """The op source run *run_id* pinned: its plan for a planned run, its declaration for a
    planless debug run. Raises `SourceError` naming why nothing can be read. *state*: the
    run as the caller already located it (the DevOps stage's host-side read), whose pin then
    decides, never a cursor the checkout at *root* carries."""
    from fr.acceptance.model import AcceptanceError
    from fr.artifacts.layout import layout_for
    from fr.run.followup import declaration_path, is_debug, pinned
    from fr.run.model import RunStateError, parse_run_state, validate_run_id
    from fr.settings import SettingsError
    from fr.verification.exit import run_plan_dir

    try:
        validate_run_id(run_id)
        layout = layout_for(root, read_only=True)
        if state is None:
            state = parse_run_state(layout.path("run", run_id).read_text())
    except (RunStateError, SettingsError, OSError, KeyError) as exc:
        raise SourceError(f"run {run_id}: its cursor cannot be read: {exc}") from exc
    if state.run != run_id:
        raise SourceError(f"run {run_id}: the run given is {state.run}")
    if not is_debug(state):
        try:
            plan_dir = run_plan_dir(root, state, layout=layout)
        except AcceptanceError as exc:
            raise SourceError(str(exc)) from exc
        if plan_dir is None:
            raise SourceError(f"run {run_id} names no plan and no declaration: no ops to read")
        return OpsSource(
            root=root, key=plan_source(root, plan_dir).key, plan_dir=plan_dir, run=state
        )
    debug = state.steps.get("debug")
    journal = (debug.emitted or {}).get("debug") if debug is not None else None
    try:
        carrier = declaration_path(layout, run_id)
        text = carrier.read_text()
        reviewed = state.steps.get("review") is not None and state.steps["review"].state == "done"
        source = pinned(state, text, reviewed=reviewed)
        if not journal:
            raise ValueError("the debug step names no journal")
        name = layout.id_of(layout.emitted(journal))
    except (ValueError, OSError, SettingsError, KeyError) as exc:
        raise SourceError(f"run {run_id}: {exc}") from exc
    if name is None or name[0] != "journal-debug":
        raise SourceError(f"run {run_id}: its debug journal is not one this layout owns")
    return OpsSource(
        root=root,
        key=f"{RUN_KEY_PREFIX}{run_id}",
        run=state,
        carrier=carrier,
        digest=source.digest,
        journal_name=name[1],
        declaration=text,
    )
