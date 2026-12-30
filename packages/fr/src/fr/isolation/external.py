"""ExternalTarget — adopt a preparer-built containment (spec §A, Type 1).

Mode `external`: another process (a k8s run pod, an image build, an attach
script) stood the container up — the checkout, the authenticated agent, and the
secrets are already inside, and it signals "this environment is contained and
prepared for fr" by writing the `.fr-isolation` marker itself at the checkout
toplevel with `mode="external"`. The marker is the hand-off artifact; there is no
probing, so an unprepared container is never silently treated as isolated.

fr adopts that containment instead of isolating a second time: `up` validates the
marker, ensures the requested feature branch in place (the preparer chose the
base, fr names the branch), records `IsolationState`, and fills the branch into
the marker. `exec` is a plain subprocess in the checkout with the inherited env —
the exec-bridge stays the uniform surface skills call, it just stops crossing a
container boundary. The checkout and container belong to the preparer: `down`
retires fr's state file and the marker's branch claim ONLY (never the marker
file, the checkout, or the container), and `restart`/`stats` refuse outright.
Implements the `Target` protocol directly — no devcontainer inheritance.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fr.isolation import requires
from fr.isolation.branchrefs import fetch_placement, run_network
from fr.isolation.preserve import TeardownReport
from fr.isolation.reap import GcAction
from fr.isolation.runner import Runner, subprocess_runner
from fr.isolation.types import (
    IsolationError,
    IsolationState,
    _git_common_dir,
    carried_state,
    delete_state,
    require_acts_for_placement,
    save_state,
)

_MARKER = ".fr-isolation"
_EXTERNAL = "externally managed — restart/inspect the container via its owner, not fr"
# gc's verdict detail for an adopted checkout — shared with the worktree gc,
# which classifies but never reaps a workspace recorded as external (gh#569).
GC_EXTERNAL_DETAIL = (
    "externally managed — the preparer owns cleanup (tear the container "
    "down through its owner); fr never removes an adopted checkout"
)


def _container_evidence() -> bool:
    """Corroboration that we really are inside a container (spec §C) — any of the
    docker/podman sentinel files or the k8s service-host env var."""
    return (
        Path("/.dockerenv").exists()
        or Path("/run/.containerenv").exists()
        or bool(os.environ.get("KUBERNETES_SERVICE_HOST"))
    )


class ExternalTarget:
    def __init__(self, repo_root: Path, runner: Runner = subprocess_runner) -> None:
        # The checkout IS the isolation boundary — resolve to match the realpath
        # the marker records, but do NOT normalize to a main-worktree root: an
        # external checkout is a primary checkout, not a linked worktree.
        self.repo_root = Path(repo_root).resolve()
        self.run = runner

    @classmethod
    def detect(cls, repo: Path, runner: Runner = subprocess_runner) -> ExternalTarget | None:
        """Cheap marker probe for `_target` selection: a valid `external` marker
        at the CWD'S git toplevel → an instance that owns every subcommand;
        otherwise None (fall through to `fr.isolation.mode`).
        Never raises — an absent/foreign marker, a non-repo dir, or a bare host
        with no container evidence is a routing signal, not an error.

        Resolves `git rev-parse --show-toplevel` first (spec §A Selection), so a
        command issued from a SUBDIRECTORY of the prepared checkout still finds
        the marker at the toplevel instead of falling through to devcontainer.
        And it requires live container evidence (spec §A hardening / §C): a
        forged marker on a bare host never routes here — the preparer's claim is
        only adopted when corroborated by /.dockerenv, /run/.containerenv, or
        $KUBERNETES_SERVICE_HOST (not probe-based auto-detection — the marker is
        still the trigger; evidence is corroboration)."""
        top = runner(["git", "rev-parse", "--show-toplevel"], cwd=repo)
        toplevel = (top.stdout or "").strip()
        if top.returncode != 0 or not toplevel:
            return None  # not a git repo — nothing to adopt
        target = cls(Path(toplevel), runner)
        try:
            target._load_marker()
        except IsolationError:
            return None
        if not _container_evidence():
            return None  # forged marker on a bare host — never adopt
        return target

    # ---------- marker ----------

    def _marker_path(self) -> Path:
        return self.repo_root / _MARKER

    def _load_marker(self) -> dict[str, Any]:
        """Read + validate the preparer's marker: present, `mode="external"`, and
        recorded toplevel == actual toplevel (defeats a marker copied elsewhere)."""
        p = self._marker_path()
        if not p.is_file():
            raise IsolationError(
                f"no {_MARKER} marker at {self.repo_root} — external mode requires the "
                "preparer to write one (the containment hand-off artifact). See spec §A."
            )
        try:
            data: dict[str, Any] = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError) as e:
            raise IsolationError(f"unreadable {_MARKER} marker at {self.repo_root}: {e}") from e
        if data.get("mode") != "external":
            raise IsolationError(
                f"{_MARKER} marker at {self.repo_root} is not mode 'external' "
                f"(got {data.get('mode')!r}) — not an externally prepared containment."
            )
        recorded = Path(str(data.get("toplevel", ""))).resolve()
        if recorded != self.repo_root:
            raise IsolationError(
                f"{_MARKER} marker records toplevel {recorded} but the actual toplevel is "
                f"{self.repo_root} — a stale or copied marker. Refusing to adopt."
            )
        return data

    def _set_marker_branch(
        self,
        branch: str,
        placement: str | None = None,
        tracking: dict[str, str] | None = None,
        acts_for: str | None = None,
    ) -> None:
        """Rewrite the marker's `branch` claim in place, preserving every other
        preparer-written field. Never unlinks the file — it is the preparer's.

        Parses defensively: `down` calls this AFTER `delete_state`, so a marker
        that turned corrupt must surface a clear IsolationError, not a raw
        JSONDecodeError traceback (mirrors `_load_marker`'s guarded parse)."""
        p = self._marker_path()
        if not p.is_file():
            return
        try:
            data = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError) as e:
            raise IsolationError(f"unreadable {_MARKER} marker at {self.repo_root}: {e}") from e
        data["branch"] = branch
        if placement is not None:
            data["placement"] = placement  # R23 "sticky", as the local targets record it
        if tracking is not None:
            data["tracking"] = tracking  # R24 "the local record"
        if acts_for is not None:
            data["acts_for"] = acts_for  # R13 (gate-blockers-shared)
        else:
            data.pop("acts_for", None)  # never a key left from another branch's `up`
        p.write_text(json.dumps(data, indent=2) + "\n")

    def _exclude_marker(self) -> None:
        """Git-exclude the adopted marker so an in-container agent can't commit
        it in a repo that lacks a `.gitignore` entry (mirrors the local target's
        `_write_isolation_marker` info/exclude append). The marker is the
        preparer's file — fr never stages it."""
        exclude = _git_common_dir(self.repo_root) / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        existing = exclude.read_text().splitlines() if exclude.is_file() else []
        if _MARKER not in existing:
            with exclude.open("a") as fh:
                fh.write(f"{_MARKER}\n")

    # ---------- lifecycle ----------

    def up(
        self,
        profile: str | None,
        branch: str,
        path: Path | None = None,
        base: str | None = None,
        no_fetch: bool = False,
        stealth: Any = None,
        acts_for: str | None = None,
    ) -> IsolationState:
        self._load_marker()  # validate before touching anything
        placement = fetch_placement(
            self.repo_root,
            branch,
            no_fetch,
            lambda argv: run_network(self.run, self.repo_root, argv),
            stealth,
        )
        require_acts_for_placement(placement, acts_for)
        if profile is not None:
            print(
                f"[fr] note: --profile {profile!r} ignored in external mode — the "
                "environment is not fr's to select (spec §A).",
                file=sys.stderr,
            )
        self._ensure_branch(branch)
        state = carried_state(
            self.repo_root,
            branch,
            self.repo_root,
            "external",
            "external",
            placement=placement,
            tracking=stealth.text if stealth is not None else None,
            acts_for=acts_for,
        )
        save_state(state)
        tracking = None
        if state.placement == "stealth" and state.tracking is not None:
            from fr.placement.stealth import marker_entry, parse_ref, target_dir

            tracking = marker_entry(parse_ref(state.tracking), target_dir(self.repo_root))
        self._set_marker_branch(branch, state.placement, tracking, acts_for=state.acts_for)
        self._exclude_marker()
        return state

    def _ensure_branch(self, branch: str) -> None:
        """Put the requested feature branch in place, without ever cutting a new
        base — the preparer chose the base (spec §A). HEAD already the branch →
        no-op (idempotent); the branch exists → `git switch <branch>`; otherwise
        `git switch -c <branch>` from current HEAD. Before anything switches, the
        start is checked against the landings recorded for the branch (spec R7)."""
        head = self.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=self.repo_root)
        on_branch = (head.stdout or "").strip() == branch
        listed = "" if on_branch else self._listed(branch)
        landings = requires.required(self.repo_root, branch, run=self.run)
        if landings:
            ref = f"refs/heads/{branch}" if listed else "HEAD"
            where = f"local branch {branch}" if listed else f"HEAD of {self.repo_root}"
            commit = requires.commit_at(self.repo_root, ref, run=self.run) or ref
            requires.check(
                self.repo_root,
                branch,
                commit,
                where,
                landings,
                kind="external",
                checkout=self.repo_root,
                run=self.run,
            )
        if on_branch:
            return
        argv = ["git", "switch", branch] if listed else ["git", "switch", "-c", branch]
        result = self.run(argv, cwd=self.repo_root)
        if result.returncode != 0:
            raise IsolationError(f"git switch failed: {result.stderr}")

    def _listed(self, branch: str) -> str:
        listed = self.run(["git", "branch", "--list", branch], cwd=self.repo_root)
        return (listed.stdout or "").strip()

    def exec(self, state: IsolationState, argv: list[str]) -> int:
        """Plain subprocess in the checkout, inherited env — no container boundary
        crossed. capture=False streams output live, matching exec passthrough."""
        return self.run(argv, cwd=state.worktree, capture=False, env=os.environ).returncode

    def restart(self, state: IsolationState, force: bool = False) -> str:
        raise IsolationError(_EXTERNAL)

    def stop(self, state: IsolationState) -> str:
        raise IsolationError(_EXTERNAL)

    def rebuild(self, state: IsolationState, no_cache: bool = False) -> str:
        raise IsolationError(_EXTERNAL)

    def stats(self, state: IsolationState) -> dict[str, str] | None:
        raise IsolationError(_EXTERNAL)

    def status(self, state: IsolationState) -> dict[str, Any]:
        """Mode/toplevel/branch + the keys the shared CLI text renderer reads
        (`profile`, `worktree`, `pr`) so `fr isolation status` renders an
        external workspace without a KeyError. The checkout IS the workspace
        (worktree == toplevel); `profile` is the sentinel "external"; `pr` is
        None — a PR is the preparer's/operator's concern, not fr's to probe
        from inside an adopted containment."""
        return {
            "mode": "external",
            "repo": str(self.repo_root),
            "toplevel": str(self.repo_root),
            "worktree": str(self.repo_root),
            "branch": state.branch,
            "profile": "external",
            "container": _container_evidence(),
            "pr": None,
        }

    def down_refusal(self, state: IsolationState) -> str | None:
        """External `down` has no refusal guard — it only retires fr's claim."""
        return None

    def down(
        self, state: IsolationState, force: bool = False, preserve: bool = True
    ) -> TeardownReport:
        """Retire fr's state file and the marker's branch claim ONLY. The checkout
        and container belong to the preparer — no worktree removal, no docker, and
        the marker file itself is never unlinked.

        Deliberately does NOT fire the opportunistic gc sweep the worktree modes
        run (#423): a host-wide reap launched from inside someone else's prepared
        container is scope creep, and there is nothing here for it to reconcile —
        `gc` in this mode reports rather than reaps.
        """
        if not preserve and not force:
            raise IsolationError(
                "--no-preserve is only valid with --force — the same rule as every "
                "other target, even though an external down destroys nothing."
            )
        delete_state(state.repo_root, state.branch)
        self._set_marker_branch("")
        # Nothing is destroyed, so nothing is preserved or ended (spec §3.F).
        return TeardownReport(branch=state.branch)

    def gc(
        self, dry_run: bool = False, report: Callable[[GcAction], None] | None = None
    ) -> list[GcAction]:
        """Report the containment; never reap it (#423).

        gc previously refused this mode outright (exit 2, no output), which left
        unattended automation — the whole point of `--format json` — with no
        answer at all in a prepared container. fr cannot honestly reconcile a
        checkout it does not own: the container, its lifecycle, and its teardown
        belong to the preparer. So the sweep returns exactly ONE action stating
        that, keeping the output contract identical across modes.

        `dry_run` is accepted for interface parity and ignored — the verdict is
        already read-only, so both spellings return the same report. `report` is
        called with it, as `GcSweeper.gc` does.
        """
        branch = ""
        try:
            branch = str(self._load_marker().get("branch") or "")
        except IsolationError:
            pass  # unreadable/foreign marker — still report, just without a branch
        action = GcAction(
            str(self.repo_root), branch or None, "external", "skipped", GC_EXTERNAL_DETAIL
        )
        if report is not None:
            report(action)
        return [action]
