"""`fr run start` repins the consumer pipeline first (spec 2026-12-02-consumer-ci-pin R6, R7).

Two halves, because a tag that cannot be read must refuse before any workspace exists:

- `preflight(base_root)` runs before isolation is ensured. When some consumer pipeline
  in the base checkout pins an fr older than this one, it resolves this fr's release
  commit once (raising `FrPinError`, naming the tag); otherwise it reads nothing.
- `apply(workspace_root, pin)` runs once the workspace exists and before the run file
  is written, and moves every older pin there to `pin` (or, with no pin, resolves it
  itself if the workspace alone has an older line), and commits the change on the run's
  branch as its own commit, `chore(fr): repin consumer pipeline to <tag>`.

Both are skipped under `FR_SKIP_MIGRATION=1`, the bypass the migration gate names.
Engine code: no `typer`, no console, no `fr.commands` (`test_run_writes_layering`).
"""

from __future__ import annotations

from pathlib import Path

from fr.acceptance.pin import FrPin, FrPinError, older_pins, repin, resolve_fr_pin, tag_for_version
from fr.artifacts.trigger import skip_requested

__all__ = ["FrPinError", "apply", "preflight", "refusal", "skipped"]


def _running() -> str:
    import fr

    return fr.__version__


def skipped() -> bool:
    return skip_requested()


def refusal(error: FrPinError) -> str:
    """The line `fr run start` refuses with when the tag cannot be read (R7)."""
    return (
        f"{error}; nothing was written. To start without moving the consumer "
        "pipeline's pin, set FR_SKIP_MIGRATION=1"
    )


def preflight(base_root: Path) -> FrPin | None:
    """This fr's release pin when `base_root` holds an older consumer pin, else None.

    Raises `FrPinError` when the tag cannot be read; writes nothing."""
    if skipped():
        return None
    running = _running()
    if not older_pins(base_root, running):
        return None
    from fr.acceptance import pin as pin_mod

    return resolve_fr_pin(running, ls_remote=pin_mod.default_ls_remote)


def apply(workspace_root: Path, pin: FrPin | None) -> list[str]:
    """Move every older consumer pin in `workspace_root` forward and commit it; the
    repo-relative paths changed. Raises `FrPinError` (writing nothing) only when no `pin`
    was resolved and the tag cannot be read."""
    if skipped():
        return []
    running = _running()
    if pin is None:
        changed = repin(workspace_root, running)
    else:
        known = pin

        def answer(tag: str) -> str:
            return f"{known.sha}\trefs/tags/{tag}\n"

        changed = repin(workspace_root, running, ls_remote=answer)
    if changed:
        from fr.records_commit import commit_records

        commit_records(
            workspace_root,
            [Path(rel) for rel in changed],
            f"chore(fr): repin consumer pipeline to {tag_for_version(running)}",
        )
    return changed
