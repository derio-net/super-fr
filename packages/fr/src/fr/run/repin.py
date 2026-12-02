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


def preflight(base_root: Path, branch: str | None = None) -> FrPin | None:
    """This fr's release pin when `base_root`, or the run's `branch` as already committed
    (local or at origin), holds an older consumer pin; else None.

    Raises `FrPinError` when the tag cannot be read; writes nothing. Reading the branch
    too means a reused branch with an older pin refuses before its workspace exists
    (review p2-r1)."""
    if skipped():
        return None
    running = _running()
    if not (older_pins(base_root, running) or _branch_has_older(base_root, branch, running)):
        return None
    from fr.acceptance import pin as pin_mod

    return resolve_fr_pin(running, ls_remote=pin_mod.default_ls_remote)


def _branch_has_older(base_root: Path, branch: str | None, running: str) -> bool:
    """Whether `branch`'s committed scaffold paths (local ref first, then origin's) hold
    an older consumer pin. Read with `git show` into a scratch tree; writes nothing in
    the repository."""
    import subprocess
    import tempfile

    from fr.acceptance.ci import SCAFFOLD_PATHS

    if not branch:
        return False
    for ref in (f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"):
        probe = subprocess.run(
            ["git", "-C", str(base_root), "rev-parse", "--verify", "--quiet", ref],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode != 0:
            continue
        with tempfile.TemporaryDirectory() as scratch:
            for rel in SCAFFOLD_PATHS.values():
                shown = subprocess.run(
                    ["git", "-C", str(base_root), "show", f"{ref}:{rel}"],
                    capture_output=True,
                    check=False,
                )
                if shown.returncode == 0:
                    dest = Path(scratch) / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(shown.stdout)
            return older_pins(Path(scratch), running)
    return False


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
        import subprocess

        from fr.records_commit import commit_records

        paths = [Path(rel) for rel in changed]
        outcome = commit_records(
            workspace_root,
            paths,
            f"chore(fr): repin consumer pipeline to {tag_for_version(running)}",
        )
        if not outcome.committed:
            # Never leave the move for the run's own commit to sweep up (review p2-r4).
            restored = subprocess.run(
                ["git", "-C", str(workspace_root), "checkout", "--", *changed],
                capture_output=True,
                check=False,
            )
            if restored.returncode != 0:
                # Never claim a restore git did not make (l-errors-r1).
                detail = (restored.stderr or b"").decode(errors="replace").strip()
                raise FrPinError(
                    f"the repin commit did not land ({outcome.reason}), and these could not "
                    f"be put back: {', '.join(changed)} ({detail or 'git checkout failed'}); "
                    "restore them with `git checkout -- <path>` before you continue"
                )
            raise FrPinError(
                f"the repin commit did not land ({outcome.reason}); the pipeline was put back"
            )
    return changed
