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
import sys
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from fr.isolation import grant
from fr.isolation.branchrefs import _main_worktree_root, fetch_placement, run_network
from fr.isolation.marker import MARKER as _MARKER
from fr.isolation.preserve import TeardownReport
from fr.isolation.reap import GcAction
from fr.isolation.runner import Runner, subprocess_runner
from fr.isolation.types import (
    IsolationError,
    IsolationState,
    carried_state,
    delete_state,
    exclude_marker,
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
        signers = fetched(root, run)
    except (grant.GrantError, IsolationError) as exc:
        return f"{root} carries a `mode: granted` marker whose grant does not hold: {exc}"
    facts = grant.facts(root, os.environ if env is None else env, run)
    return grant.problem(signed, facts, signers, _now())


def require_grant(root: Path, branch: str, run: Runner, env: Mapping[str, str]) -> None:
    """R14: in a Cloud session whose primary checkout is on *branch*, a second checkout of
    it is impossible, so `up` needs a grant. Refuse before git is asked, with the request.
    A preparer's external marker adopts the checkout instead, as it does today."""
    from fr import cloud
    from fr.isolation.external import ExternalTarget

    if not cloud.detect(env) or ExternalTarget.detect(Path(root), runner=run) is not None:
        return
    primary = _main_worktree_root(Path(root))
    head = run(["git", "symbolic-ref", "--quiet", "--short", "HEAD"], cwd=primary, timeout=30)
    if head.returncode != 0 or (head.stdout or "").strip() != branch:
        return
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
    def select(
        cls, repo: Path, runner: Runner = subprocess_runner, grant_word: str | None = None
    ) -> GrantedTarget | None:
        """This target when a grant is given, or when the toplevel's marker says `granted`
        whether or not it still holds: an adopted checkout never falls through to a mode
        that owns and removes worktrees."""
        top = _toplevel(Path(repo), runner)
        if top is None:
            return None
        if grant_word is not None or _marker_mode(top) == MODE:
            return cls(top, runner, grant_word)
        return None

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
        """The checkout's facts; a shallow clone lacking the assigned revision deepens once."""
        facts = grant.facts(self.repo_root, self.env, self.run)
        try:
            revision = grant.Grant.parse(signed.text).revision
        except grant.GrantError:
            return facts
        if facts.descends(revision) is not None:
            return facts
        shallow = self.run(
            ["git", "rev-parse", "--is-shallow-repository"], cwd=self.repo_root, timeout=30
        )
        if (shallow.stdout or "").strip() != "true":
            return facts
        run_network(self.run, self.repo_root, ["git", "fetch", "--quiet", "--unshallow", "origin"])
        return grant.facts(self.repo_root, self.env, self.run)

    def _require(self, signed: grant.SignedGrant, signers: Mapping[str, str]) -> grant.Grant:
        why = grant.problem(signed, self._facts(signed), signers, _now())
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
        marker = _read_marker(self.repo_root)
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
        placement = fetch_placement(
            self.repo_root,
            branch,
            no_fetch,
            lambda argv: run_network(self.run, self.repo_root, argv),
        )
        if profile is not None:
            print(f"[fr] note: --profile {profile!r} ignored in granted mode.", file=sys.stderr)
        state = carried_state(
            self.repo_root, branch, self.repo_root, "external", MODE, placement=placement
        )
        save_state(state)
        self._write_marker(branch, placement, signed, state.created_at)
        exclude_marker(self.repo_root)
        print(
            f"[fr] adopted {self.repo_root} for {branch} with the grant of {signed.signer}, "
            f"until {_when(g.expires)}",
            file=sys.stderr,
        )
        return state

    def _write_marker(
        self, branch: str, placement: str, signed: grant.SignedGrant, created_at: str
    ) -> None:
        data = {
            "toplevel": str(self.repo_root),
            "branch": branch,
            "mode": MODE,
            "created_at": created_at,
            "placement": placement,
            "grant": signed.marker(),
        }
        (self.repo_root / _MARKER).write_text(json.dumps(data, indent=2) + "\n")

    def _holds(self) -> str | None:
        marker = _read_marker(self.repo_root)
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
