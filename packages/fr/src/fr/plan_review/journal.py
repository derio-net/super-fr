"""Journal reads for the plan self-review and the refactor gate."""

from __future__ import annotations

from pathlib import Path

from fr._urls import is_cross_repo_spec
from fr.journal import journal_entries
from fr.journal.model import JournalEntry
from fr.parser import Plan


def plan_names(repo_root: Path | None, plan_id: str) -> tuple[str, ...]:
    """What a decision about the plan *plan_id* may call it, its id first. In the clean layout
    of a quiet or stealth branch also its folder's name, which is what its author calls it and
    is one plan's in the spec journal of one feature, and the name it had before it was
    converted (spec 2026-12-12-fr-branch-layout R9)."""
    from fr.artifacts.clean_names import RUN_SEPARATOR
    from fr.artifacts.layout import layout_for
    from fr.artifacts.paths import AmbiguousArtifactError
    from fr.settings import SettingsError

    if repo_root is None:
        return (plan_id,)
    try:
        layout = layout_for(repo_root, read_only=True)
        if layout.archives:
            return (plan_id,)
        known = layout.known_as("plan", plan_id)
    except AmbiguousArtifactError:
        raise
    except SettingsError:
        return (plan_id,)
    folder = plan_id.partition(RUN_SEPARATOR)[2]
    return tuple(dict.fromkeys([plan_id, *([folder] if folder else []), *sorted(known)]))


def plan_spec_journal_slug(plan: Plan) -> str | None:
    """The slug of the plan's same-repo spec journal, or None (no repo, no
    spec, a cross-repo spec — whose journal lives in its own repo — or a
    spec ref that is not a `.md` path)."""
    from fr.artifacts.layout import layout_for
    from fr.journal.model import spec_journal_slug

    spec = plan.meta.spec
    if plan.repo_root is None or not spec or spec in ("none", "null", "—", "-"):
        return None
    if is_cross_repo_spec(spec):
        return None
    stem = spec.rsplit("/", 1)[-1]
    if not layout_for(plan.repo_root, read_only=True).archives:
        return stem.removesuffix(".md").removesuffix("-design")  # the spec's id
    if not stem.endswith(".md"):
        return None
    return spec_journal_slug(stem[: -len(".md")])


def _spec_journal_entries(plan: Plan) -> list[JournalEntry]:
    """The plan's spec-journal entries, read-resolved (active else archived,
    like `render`/`check`: a decision outlives the spec it was logged
    against). Shared by the skeleton override and the phase-split decisions, so the two
    read the journal one way."""
    slug = plan_spec_journal_slug(plan)
    if slug is None or plan.repo_root is None:
        return []
    return journal_entries(plan.repo_root, "spec", slug)
