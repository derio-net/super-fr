"""GrantedTarget — a Cloud worker's own checkout, adopted in place with a signed grant.

Spec 2026-12-batch-cloud-worker-adoption R6, R10, R12, R13, R14. A Cloud session that
starts on its batch branch has that branch in its only checkout, so a second product
worktree of it is impossible and would add nothing. With a grant (`fr.isolation.grant`)
that names this session, repo, checkout, revision and branch, signed by a listed signer
(`fr.isolation.grant_signers`), `up` records the primary checkout as the branch's
workspace. It never makes a product worktree and never switches, resets or creates a
branch; the quiet placement's `fr` and `fr-config` worktrees stay as they are.

The checkout is the worker's: `down` removes fr's record and marker only, `gc` reports and
never removes it, and the operations fr cannot do there refuse with the reason. The state
record's `profile` is `external`, so an fr that drops `target` routes it to the external
target, which refuses a marker of another mode. Nothing is written before every check holds.
"""

from __future__ import annotations

import json
import os
import shlex
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from fr.artifacts.atomic import write_text_atomic
from fr.isolation import grant
from fr.isolation.branchrefs import _main_worktree_root, fetch_placement, run_network
from fr.isolation.grant_signers import TRACKING_REF
from fr.isolation.marker import MARKER as _MARKER
from fr.isolation.preserve import TeardownReport
from fr.isolation.reap import GcAction
from fr.isolation.runner import Runner, subprocess_runner
from fr.isolation.types import (
    IsolationError,
    IsolationState,
    carried_state,
    check_slug_free,
    delete_state,
    exclude_marker,
    list_states,
    recorded_mode,
    save_state,
)

MODE: Final = "granted"
GC_GRANTED_DETAIL = (
    "adopted with a worker grant — the checkout is the Cloud worker's; fr never removes it"
)


def _now() -> int:
    """The clock grants are judged by (a seam for tests)."""
    return int(time.time())


def _refusal(op: str) -> str:
    return (
        f"{op} is not supported in granted mode — the checkout is a Cloud worker's own, "
        "adopted in place with a grant; fr has no container or worktree of it to manage"
    )


def _toplevel(repo: Path, run: Runner) -> Path | None:
    try:
        top = run(["git", "rev-parse", "--show-toplevel"], cwd=repo, timeout=30)
    except OSError:
        return None
    text = (top.stdout or "").strip()
    return Path(text).resolve() if top.returncode == 0 and text else None


def _read_marker(root: Path) -> dict[str, Any] | None:
    """The marker at *root* as written, valid or not; None when there is none."""
    path = root / _MARKER
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise IsolationError(f"unreadable {_MARKER} marker at {root}: {exc}") from exc
    if not isinstance(data, dict):
        raise IsolationError(f"the {_MARKER} marker at {root} is not a JSON object")
    return data


def _marker_mode(root: Path) -> str | None:
    try:
        data = _read_marker(root)
    except IsolationError:
        return None
    return str(data.get("mode") or "worktree") if data is not None else None


def held_problem(
    root: Path,
    marker: Mapping[str, Any],
    env: Mapping[str, str] | None = None,
    run: Runner = subprocess_runner,
) -> str | None:
    """R7 for a `granted` marker at *root*, offline: its grant against the signers of the
    last fetched `fr-config`. None when it holds, else why (authority first, then drift)."""
    from fr.isolation.grant_signers import fetched

    try:
        signed = grant.SignedGrant.from_marker(marker.get("grant"))
        named = grant.Grant.parse(signed.text).branch
        signers = fetched(root, run)
    except (grant.GrantError, IsolationError) as exc:
        return f"{root} carries a `mode: granted` marker whose grant does not hold: {exc}"
    if marker.get("branch") != named:
        return (
            f"{root}'s marker names branch {marker.get('branch')!r}, but its grant is for {named!r}"
        )
    facts = grant.facts(root, os.environ if env is None else env, run)
    return grant.problem(signed, facts, signers, _now())


def require_grant(
    root: Path, branch: str, run: Runner, env: Mapping[str, str], *, fetch: bool = True
) -> None:
    """R14: in a Cloud session whose primary checkout is on *branch*, a second checkout of
    it is impossible, so `up` needs a grant. Refuse before git is asked, with the request.
    A preparer's external marker adopts the checkout instead, as it does today."""
    from fr import cloud
    from fr.isolation.external import ExternalTarget

    if not cloud.detect(env) or ExternalTarget.detect(Path(root), runner=run) is not None:
        return
    from fr.isolation.grant_signers import unavailable

    primary = _main_worktree_root(Path(root))
    if grant.branch_of(run, primary) != branch:
        return
    why = unavailable(primary, env, run, fetch=fetch)
    if why is not None:
        raise IsolationError(
            f"{branch} is checked out in this Cloud session's primary checkout {primary}, so git "
            f"cannot make a second checkout of it, and no worker grant can adopt it here: {why}"
        )
    try:
        text = grant.request_text(grant.request_for(grant.facts(primary, env, run)))
    except grant.GrantError as exc:
        text = f"(no request can be made here: {exc})"
    raise IsolationError(
        f"{branch} is checked out in this Cloud session's primary checkout {primary}, so git "
        "cannot make a second checkout of it; using this one in place needs a worker grant "
        "signed by the operator. End the turn blocked, with this request as what you need:\n"
        f"{text}"
    )


@dataclass(frozen=True)
class Adoption:
    """A primary checkout fr holds as granted: its marker says so, or a record does."""

    primary: Path
    branch: str | None
    """The adopted branch; None when the marker and records name none, or more than one."""
    problem: str | None
    """Why fr cannot use it as it is (an unreadable marker, several branches), with the way out."""


def adoption(root: Path, run: Runner) -> Adoption | None:
    """The adoption of *root*'s primary checkout, wherever in the repo *root* is (the
    checkout itself or the quiet `fr` worktree), or None. A corrupt or missing marker beside
    a `granted` record is still an adoption, so it never falls through to another mode."""
    top = _toplevel(Path(root), run)
    if top is None:
        return None
    primary = _main_worktree_root(top).resolve()
    records = [s for s in list_states(primary) if recorded_mode(s) == MODE]
    try:
        marker, unreadable = _read_marker(primary), None
    except IsolationError as exc:
        marker, unreadable = None, str(exc)
    marked = marker is not None and marker.get("mode") == MODE
    if not marked and not records:
        return None
    branches = {s.branch for s in records}
    recorded = marker.get("branch") if marked and marker is not None else None
    if isinstance(recorded, str) and recorded:
        branches.add(recorded)
    # No branch at all (a marker without one, no record) is unknown, not several: a valid
    # grant given to `up` names it and replaces the marker.
    branch = next(iter(branches)) if len(branches) == 1 else None
    again = (
        f"`fr isolation up --branch {shlex.quote(branch)} --grant <grant>`"
        if branch
        else "`fr isolation up --branch <branch> --grant <grant>`"
    )
    problem = None
    if unreadable is not None:
        problem = (
            f"{unreadable}, and {primary} is adopted with a worker grant: fr will use it for no "
            f"mode; remove {primary / _MARKER} and run {again} with the operator's grant"
        )
    elif len(branches) > 1:
        problem = (
            f"{primary} is recorded as adopted for several branches "
            f"({', '.join(sorted(branches))}); `fr isolation down --branch <b>` each, then "
            f"run {again}"
        )
    return Adoption(primary, branch, problem)


def claim(
    root: Path, branch: str, run: Runner, grant_word: str | None = None
) -> GrantedTarget | None:
    """The target for *branch* at *root* when a grant is given or the repo's primary checkout
    is adopted; None otherwise. An adoption refuses any other branch (R10) and is unusable
    while its marker is unreadable. `up` and `fr run start` both ask this first."""
    found = adoption(root, run)
    if found is None:
        if grant_word is None:
            return None
        top = _toplevel(Path(root), run)
        if top is None:
            raise IsolationError(f"{root} is not a git checkout a worker grant can adopt")
        return GrantedTarget(top, run, grant_word)
    if found.problem is not None:
        raise IsolationError(found.problem)
    if found.branch is not None and found.branch != branch:
        raise IsolationError(
            f"{found.primary} is adopted with a worker grant for {found.branch!r}; fr will not "
            f"use it for {branch!r}, and it stays on its branch"
        )
    return GrantedTarget(found.primary, run, grant_word)


class GrantedTarget:
    mode = MODE

    def __init__(
        self,
        repo_root: Path,
        runner: Runner = subprocess_runner,
        grant_word: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        # The primary checkout is the workspace: resolved, never normalized elsewhere.
        self.repo_root = Path(repo_root).resolve()
        self.run = runner
        self.grant_word = grant_word
        self.env = os.environ if env is None else env

    @classmethod
    def select(cls, repo: Path, runner: Runner = subprocess_runner) -> GrantedTarget | None:
        """This target while the repo's primary checkout is adopted (`adoption`), whether or
        not its grant still holds: it never falls through to a mode that owns and removes
        worktrees."""
        found = adoption(Path(repo), runner)
        return None if found is None else cls(found.primary, runner)

    # ---------- the grant ----------

    def _signed(self) -> grant.SignedGrant:
        """The grant given to this call, else the one the marker holds (a resume)."""
        try:
            if self.grant_word is not None:
                return grant.decode(self.grant_word)
            marker = _read_marker(self.repo_root)
            if marker is not None and marker.get("mode") == MODE and "grant" in marker:
                return grant.SignedGrant.from_marker(marker["grant"])
        except grant.GrantError as exc:
            raise IsolationError(f"the grant does not parse: {exc}") from exc
        raise IsolationError(self._needs_grant())

    def _needs_grant(self) -> str:
        try:
            req = grant.request_for(grant.facts(self.repo_root, self.env, self.run))
            text = grant.request_text(req)
        except grant.GrantError as exc:
            text = f"(no request can be made here: {exc})"
        return (
            f"{self.repo_root} needs a worker grant signed by the operator (none was given and "
            f"its marker holds none). End the turn blocked, with this request:\n{text}"
        )

    def _facts(self, signed: grant.SignedGrant) -> grant.Facts:
        """The checkout's facts; a shallow clone deepens once when HEAD is not yet seen to
        descend from the assigned revision (absent, or cut off at a shallow boundary)."""
        facts = grant.facts(self.repo_root, self.env, self.run)
        try:
            revision = grant.Grant.parse(signed.text).revision
        except grant.GrantError:
            return facts
        if facts.descends(revision) is True:
            return facts
        shallow = self.run(
            ["git", "rev-parse", "--is-shallow-repository"], cwd=self.repo_root, timeout=30
        )
        if (shallow.stdout or "").strip() != "true":
            return facts
        run_network(self.run, self.repo_root, ["git", "fetch", "--quiet", "--unshallow", "origin"])
        return grant.facts(self.repo_root, self.env, self.run)

    def _require(self, signed: grant.SignedGrant, signers: Mapping[str, str]) -> grant.Grant:
        facts = self._facts(signed)
        if facts.branch is None:  # tolerated in an adopted workspace, never at adoption
            raise IsolationError(
                "the worker grant does not hold: HEAD is detached; adopt the checkout on the "
                "branch the grant names"
            )
        why = grant.problem(signed, facts, signers, _now())
        if why is not None:
            raise IsolationError(f"the worker grant does not hold: {why}")
        return grant.Grant.parse(signed.text)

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
        from fr.isolation.grant_signers import verified

        if stealth is not None or acts_for is not None:
            raise IsolationError(
                "a worker grant adopts a quiet checkout: no --stealth or --acts-for"
            )
        if base is not None or (path is not None and Path(path).resolve() != self.repo_root):
            raise IsolationError(
                "a worker grant adopts the checkout in place: it takes no --path or --base"
            )
        try:
            marker = _read_marker(self.repo_root)
        except IsolationError as exc:
            raise IsolationError(
                f"{exc}; remove it and run `fr isolation up --branch {shlex.quote(branch)} "
                "--grant <grant>` with the operator's grant"
            ) from exc
        check_slug_free(self.repo_root, branch)
        if marker is not None:
            mode = marker.get("mode") or "worktree"
            if mode != MODE:
                raise IsolationError(
                    f"{self.repo_root} carries a `mode: {mode}` marker; a grant adopts only a "
                    "checkout no other mode holds"
                )
            recorded = marker.get("branch")
            if isinstance(recorded, str) and recorded and recorded != branch:
                raise IsolationError(
                    f"this checkout is adopted for {recorded!r}; fr will not use it for "
                    f"{branch!r}, and it stays on its branch"
                )
        signed = self._signed()
        try:
            named = grant.Grant.parse(signed.text).branch
        except grant.GrantError as exc:
            raise IsolationError(
                f"the worker grant does not hold: the grant is malformed: {exc}"
            ) from exc
        if named != branch:
            raise IsolationError(f"the grant is for branch {named!r}, not {branch!r}")
        g = self._require(signed, verified(self.repo_root, self.env, self.run))
        tip = self._config_tip()  # `verified` just set it to the tip github.com reported
        placement = fetch_placement(
            self.repo_root,
            branch,
            no_fetch,
            lambda argv: run_network(self.run, self.repo_root, argv),
        )
        if self._config_tip() != tip:
            # The switch fetch moved fr-config past the checked tip: put the checked one back
            # for the offline checks, and adopt nothing.
            self.run(["git", "update-ref", TRACKING_REF, tip], cwd=self.repo_root, timeout=30)
            raise IsolationError(
                f"origin's {TRACKING_REF.rsplit('/', 1)[-1]} changed while the grant was being "
                "checked; nothing was adopted — run `up` again"
            )
        if profile is not None:
            print(f"[fr] note: --profile {profile!r} ignored in granted mode.", file=sys.stderr)
        state = carried_state(
            self.repo_root, branch, self.repo_root, "external", MODE, placement=placement
        )
        self._record(state, placement, signed)
        print(
            f"[fr] adopted {self.repo_root} for {branch} with the grant of {signed.signer}, "
            f"until {_when(g.expires)}",
            file=sys.stderr,
        )
        return state

    def _config_tip(self) -> str:
        done = self.run(
            ["git", "rev-parse", "--verify", "--quiet", TRACKING_REF],
            cwd=self.repo_root,
            timeout=30,
        )
        return (done.stdout or "").strip() if done.returncode == 0 else ""

    def _record(self, state: IsolationState, placement: str, signed: grant.SignedGrant) -> None:
        """The marker, written whole, then the record; a failure restores the marker that was
        there before (or none), so no half-written adoption is left to trust."""
        path = self.repo_root / _MARKER
        try:
            before: str | None = path.read_text()
        except FileNotFoundError:
            before = None
        except OSError as exc:
            raise IsolationError(f"cannot read {path}: {exc}; nothing was adopted") from exc
        data = {
            "toplevel": str(self.repo_root),
            "branch": state.branch,
            "mode": MODE,
            "created_at": state.created_at,
            "placement": placement,
            "grant": signed.marker(),
        }
        try:
            exclude_marker(self.repo_root)
            write_text_atomic(path, json.dumps(data, indent=2) + "\n")
            save_state(state)
        except OSError as exc:
            try:
                if before is None:
                    path.unlink(missing_ok=True)
                else:
                    write_text_atomic(path, before)
            except OSError:
                path.unlink(missing_ok=True)
            raise IsolationError(
                f"could not record the adoption of {self.repo_root}: {exc}; nothing was adopted"
            ) from exc

    def _holds(self) -> str | None:
        try:
            marker = _read_marker(self.repo_root)
        except IsolationError as exc:
            return str(exc)
        if marker is None or marker.get("mode") != MODE:
            return f"{self.repo_root} carries no `mode: granted` marker"
        return held_problem(self.repo_root, marker, self.env, self.run)

    def exec(self, state: IsolationState, argv: list[str]) -> int:
        why = self._holds()
        if why is not None:
            raise IsolationError(f"the worker grant does not hold: {why}")
        return self.run(argv, cwd=state.worktree, capture=False, env=os.environ).returncode

    def restart(self, state: IsolationState, force: bool = False) -> str:
        raise IsolationError(_refusal("restart"))

    def stop(self, state: IsolationState) -> str:
        raise IsolationError(_refusal("stop"))

    def rebuild(self, state: IsolationState, no_cache: bool = False) -> str:
        raise IsolationError(_refusal("rebuild"))

    def stats(self, state: IsolationState) -> dict[str, str] | None:
        raise IsolationError(_refusal("--stats"))

    def status(self, state: IsolationState) -> dict[str, Any]:
        """The keys the CLI renderer reads, plus `grant`: its signer and expiry, or why it
        does not hold."""
        why = self._holds()
        shown = why
        if why is None:
            signed = self._signed()
            g = grant.Grant.parse(signed.text)
            shown = f"signer={signed.signer} expires={_when(g.expires)}"
        return {
            "mode": MODE,
            "repo": str(self.repo_root),
            "toplevel": str(self.repo_root),
            "worktree": str(self.repo_root),
            "branch": state.branch,
            "profile": "external",
            "container": False,
            "pr": None,
            "grant": shown,
        }

    def down_refusal(self, state: IsolationState) -> str | None:
        return None

    def down(
        self, state: IsolationState, force: bool = False, preserve: bool = True
    ) -> TeardownReport:
        """fr's record and marker go; the checkout, its branch and its files stay."""
        if not preserve and not force:
            raise IsolationError("--no-preserve is only valid with --force")
        delete_state(state.repo_root, state.branch)
        marker = self.repo_root / _MARKER
        if _marker_mode(self.repo_root) == MODE:
            marker.unlink(missing_ok=True)
        return TeardownReport(branch=state.branch)

    def gc(
        self, dry_run: bool = False, report: Callable[[GcAction], None] | None = None
    ) -> list[GcAction]:
        """Report the adopted checkout; never reap it."""
        branch = None
        try:
            marker = _read_marker(self.repo_root)
            branch = str(marker.get("branch") or "") or None if marker else None
        except IsolationError:
            pass
        action = GcAction(str(self.repo_root), branch, MODE, "skipped", GC_GRANTED_DETAIL)
        if report is not None:
            report(action)
        return [action]


def _when(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
