"""`fr triage scope show` and the `fr triage claim` group (spec 2026-10-06-triage-claims §3.A,
§3.E; R1, R7, R9).

`claim list` reads facts only. `claim sync`, `take` and `release` print what they would write
and write it only under `--yes`, through `fr.triage.claim_sync` / `fr.triage.claim_writes`.
The forge client, the scope id and the scope config come from `triage_batch_cmd.claim_env`,
the one resolver the batch verbs share.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer
import yaml

from fr.artifacts.atomic import write_text_atomic
from fr.commands import triage_batch_cmd
from fr.commands.triage_cmd import (
    DirOpt,
    OrgOpt,
    RepoOpt,
    WorkspaceOpt,
    _load_state,
    _scope,
    console,
    print_claim_sets,
    resolve_state_dir,
    triage_app,
)
from fr.commands.triage_cmd import fail as _fail
from fr.ghclient import UnsupportedForgeOperation
from fr.hostclient import FORGE_ERRORS
from fr.triage import claim_writes as cw
from fr.triage.check import claim_sets
from fr.triage.claim_sync import ClaimEnv, SyncResult, execute, plan_sync, record_releases
from fr.triage.claims import SCOPE_ID_PATTERN, Claim, expired, from_issue_claim, holder, stale
from fr.triage.errors import TriageError
from fr.triage.model import (
    Batch,
    ClaimTakenEvent,
    Facts,
    load_facts,
    load_judgements,
    normalize_key,
)
from fr.triage.scope_config import default_board_name, load_scope_config, scope_id

scope_app = typer.Typer(name="scope", help="This triage scope's identity and config.")
claim_app = typer.Typer(
    name="claim",
    help="Claims: which scope may act on an issue (fr:claimed plus a marker comment).",
    no_args_is_help=True,
)
triage_app.add_typer(scope_app)
triage_app.add_typer(claim_app)

YesOpt = Annotated[bool, typer.Option("--yes", help="Write; without it, print the plan.")]
StaleOpt = Annotated[
    bool,
    typer.Option(
        "--stale",
        help="Also act on another scope's live claim whose heartbeat is stale (R8): the "
        "operator's override for a holder that stopped refreshing.",
    ),
]
KeyArg = Annotated[str, typer.Argument(help="The issue, <repo-name>#<n>.")]


def _now() -> datetime:
    """The clock claims are judged by; tests replace it."""
    return datetime.now(UTC)


@scope_app.command("show")
def scope_show_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Print the scope's name, id, state directory and scope config. Never touches the forge."""
    scope = _scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace)
    try:
        sid, config = scope_id(scope), load_scope_config(target)
    except TriageError as exc:
        _fail(str(exc))
    console.print(f"name: {scope.name}", markup=False, soft_wrap=True)
    console.print(f"id: {sid}", markup=False)
    console.print(f"state dir: {target}", markup=False, soft_wrap=True)
    console.print(
        f"board name: {config.board_name or default_board_name(scope)}",
        markup=False,
        soft_wrap=True,
    )
    body = yaml.safe_dump(config.model_dump(), sort_keys=False).rstrip()
    console.print("config:", markup=False)
    for line in body.splitlines():
        console.print(f"  {line}", markup=False, soft_wrap=True)


@claim_app.command("list")
def claim_list_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """This scope's held-elsewhere, expired and owed claims, from facts.

    Exits 0 whatever they hold; 2 when facts.json is missing or a state file is unreadable."""
    scope = _scope(repo, org)
    target, facts, judgements = _load_state(scope, dir_override, workspace)
    env = triage_batch_cmd.claim_env(target, facts)
    print_claim_sets(claim_sets(facts, judgements, env.me, _now()))


def _say_result(result: SyncResult) -> None:
    for op, done in result.done:
        console.print(f"  {op.kind} {op.label}: {done.action}", markup=False)
    for h in result.held:
        console.print(
            f"  held {h.key} ({h.batch}) by {h.holder.signer} (batch {h.holder.batch})",
            markup=False,
        )


@claim_app.command("sync")
def claim_sync_command(
    yes: YesOpt = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Write every owed claim, due refresh and owed release (R3, R8, R10, R11)."""
    scope = _scope(repo, org)
    target, facts, judgements = _load_state(scope, dir_override, workspace, acts=yes)
    env = triage_batch_cmd.claim_env(target, facts)
    now = _now()
    plan = plan_sync(env, judgements.batches, now)
    for op in plan.ops:
        if op.kind == "claim":
            console.print(f"claim {op.key} for {op.batch}", markup=False)
        else:
            console.print(f"{op.kind} {op.label}", markup=False)
    for h in plan.held:
        console.print(
            f"held {h.key} ({h.batch}): {h.holder.signer} holds it for batch {h.holder.batch}, "
            f"expires {h.holder.expires.isoformat()}",
            markup=False,
            soft_wrap=True,
        )
    if not plan.ops:
        console.print("nothing owed", markup=False)
        return
    if not yes:
        console.print(
            "nothing written; re-run with `fr triage claim sync --yes` to write", markup=False
        )
        return
    try:
        result = execute(env, plan.ops, now)
    except UnsupportedForgeOperation as exc:
        _fail(str(exc))
    _say_result(result)
    _record(target, facts, judgements.batches, result, now)
    if result.failed:
        _fail(
            "these were not written; re-run to complete: "
            + "; ".join(f"{op.kind} {op.key}: {why}" for op, why in result.failed),
            code=1,
        )


def _record(
    target: Path, facts: Facts, batches: list[Batch], result: SyncResult, now: datetime
) -> None:
    """Append the `claims_released` events `result` earned, through the one writer."""
    recorded = record_releases(batches, result, now)
    if recorded != list(batches):
        triage_batch_cmd._write(target, recorded, facts, read=list(batches))


def _foreign(env: ClaimEnv, key: str) -> tuple[Claim | None, Claim | None]:
    """(this scope's claim, the foreign holder) on *key*, from facts."""
    issue = env.issue(key)
    claims = [from_issue_claim(c) for c in issue.claims] if issue is not None else []
    own = next((c for c in claims if c.signer == env.me), None)
    return own, holder(claims, env.me)


def _check_displace(rival: Claim, now: datetime, allow: cw.Allow, key: str, verb: str) -> None:
    """Exit 2, nothing written, when *allow* does not let this scope displace *rival*
    as facts show it; the writer judges the same again on the forge's re-read."""
    try:
        cw.may_displace(rival, now, allow, key, verb)
    except cw.ClaimError as exc:
        _fail(str(exc))


def _repo_of(env: ClaimEnv, key: str) -> tuple[str, int]:
    owner_repo = env.owner_repo(key)
    if owner_repo is None:
        _fail(f"{key}: its repo is not in this scope's facts")
    return owner_repo, int(key.rpartition("#")[2])


def _write_one(call: Callable[[], cw.Outcome], key: str) -> cw.Outcome:
    try:
        out: cw.Outcome = call()
    except (cw.ClaimError, UnsupportedForgeOperation) as exc:
        _fail(str(exc))
    except FORGE_ERRORS as exc:
        _fail(f"{key}: {exc}", code=1)
    return out


@claim_app.command("take")
def claim_take_command(
    key: KeyArg,
    batch: Annotated[str, typer.Option("--batch", help="This scope's batch holding the issue.")],
    yes: YesOpt = False,
    stale_ok: StaleOpt = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Replace another scope's EXPIRED claim with this scope's, for *batch* (R9); with
    --stale, a live one whose holder stopped refreshing (gh#1123)."""
    scope = _scope(repo, org)
    target, facts, judgements = _load_state(scope, dir_override, workspace, acts=yes)
    key = normalize_key(key)
    chosen = next((b for b in judgements.batches if b.id == batch.lower()), None)
    if chosen is None or key not in chosen.ids:
        _fail(f"{key} is not a member of a batch {batch!r} of this scope; take names its batch")
    env = triage_batch_cmd.claim_env(target, facts)
    now = _now()
    _, rival = _foreign(env, key)
    allow: cw.Allow = "stale" if stale_ok else "expired"
    if rival is not None:
        _check_displace(rival, now, allow, key, "taken")
    who = f"{rival.signer} (batch {rival.batch})" if rival is not None else "its holder"
    console.print(f"take {key} from {who} for batch {chosen.id}", markup=False, soft_wrap=True)
    if not yes:
        console.print("nothing written; re-run with --yes to take it", markup=False)
        return
    owner_repo, number = _repo_of(env, key)
    # The take makes the member owed (gh#1120): without the event a wave-less, undispatched
    # batch owes nothing, and the next sync would release the claim just written. It is
    # recorded FIRST (post-merge truth R5), so a failed write leaves the forge untouched and
    # a forge write that lands can never be released by a sync that does not know of it.
    event = ClaimTakenEvent(kind="claim_taken", at=now, keys=[key])
    taken = chosen.model_copy(update={"events": [*chosen.events, event]})
    batches = [taken if b.id == chosen.id else b for b in judgements.batches]
    triage_batch_cmd._write(target, batches, facts, read=list(judgements.batches))
    try:
        out = cw.take(
            env.client(owner_repo),
            owner_repo,
            number,
            me=env.me,
            batch=chosen.id,
            expiry=env.expiry,
            now=now,
            trusted=env.trusted(owner_repo),
            allow=allow,
        )
    except (cw.ClaimError, UnsupportedForgeOperation) as exc:
        _withdraw_take(target, facts, chosen.id, event, str(exc))
    except FORGE_ERRORS as exc:
        _fail(
            f"{key}: {exc}. The take stays recorded for batch {chosen.id}; "
            "`fr triage claim sync --yes` finishes it"
        )
    if isinstance(out, cw.Held):
        _withdraw_take(
            target,
            facts,
            chosen.id,
            event,
            f"{key}: still held by {out.claim.signer} (batch {out.claim.batch})",
        )
    console.print(f"took {key} for batch {chosen.id}", markup=False)


def _withdraw_take(
    target: Path, facts: Facts, batch_id: str, event: ClaimTakenEvent, why: str
) -> NoReturn:
    """Remove the `claim_taken` event `take` just recorded, because the forge refused the
    take: no take is recorded for a take that did not happen. Exits 2 naming *why*; when the
    withdrawal write fails too, it names the stray event instead."""
    try:
        current = load_judgements(target / "judgements.yaml").batches
        cleaned = [
            b.model_copy(update={"events": [e for e in b.events if e != event]})
            if b.id == batch_id
            else b
            for b in current
        ]
        triage_batch_cmd._save(target, cleaned, facts, read=list(current))
    except TriageError as exc:
        _fail(
            f"{why}. The recorded claim_taken event on batch {batch_id} could not be withdrawn "
            f"({exc}); remove it by hand"
        )
    _fail(why)


@claim_app.command("release")
def claim_release_command(
    key: KeyArg,
    yes: YesOpt = False,
    stale_ok: StaleOpt = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Withdraw this scope's claim on *key* at any time, or another scope's once expired
    (R9); with --stale, once its heartbeat is stale (gh#1123)."""
    scope = _scope(repo, org)
    target, facts, _ = _load_state(scope, dir_override, workspace, acts=yes)
    key = normalize_key(key)
    env = triage_batch_cmd.claim_env(target, facts)
    now = _now()
    own, rival = _foreign(env, key)
    allow: cw.Allow = "stale" if stale_ok else "expired"
    if own is not None:
        of = env.me
        console.print(f"release this scope's claim on {key} (batch {own.batch})", markup=False)
    elif rival is not None:
        _check_displace(rival, now, allow, key, "released")
        of = rival.signer
        state = "expired" if expired(rival, now) else "stale"
        console.print(
            f"release the {state} claim of {rival.signer} on {key} (batch {rival.batch})",
            markup=False,
        )
    else:
        console.print(f"{key}: facts show no claim to release", markup=False)
        return
    if not yes:
        console.print("nothing written; re-run with --yes to release it", markup=False)
        return
    owner_repo, number = _repo_of(env, key)
    _write_one(
        lambda: cw.release(
            env.client(owner_repo),
            owner_repo,
            number,
            me=env.me,
            now=now,
            trusted=env.trusted(owner_repo),
            of=of,
            allow=allow,
        ),
        key,
    )
    console.print(f"released {key}", markup=False)


@scope_app.command("retire")
def scope_retire_command(
    signer: Annotated[str, typer.Argument(help="The scope id to retire, s-<8 hex>.")],
    force: Annotated[
        bool,
        typer.Option("--force", help="Also release its claims whose heartbeat is fresh."),
    ] = False,
    yes: YesOpt = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Release every claim another scope holds in this scope's facts, in one pass
    (gh#1123): the operator's way to retire a scope that stopped. Refused while any of
    its claims is fresh (R8), unless --force. Each marker is released naming this scope.
    A CLOSED issue it holds (gh#1210) is settled: its run is over, so `fr:in-progress`
    comes off with `fr:claimed` once no other scope's claim stands (post-merge truth R1)."""
    if not re.fullmatch(SCOPE_ID_PATTERN, signer):
        _fail(f"{signer!r} is not a scope id (s-<8 hex>); `fr triage claim list` names them")
    scope = _scope(repo, org)
    target, facts, _ = _load_state(scope, dir_override, workspace, acts=yes)
    env = triage_batch_cmd.claim_env(target, facts)
    if signer == env.me:
        _fail(f"{signer} is this scope; release its claims with `fr triage claim release <key>`")
    now = _now()
    held = [
        (i.key, c)
        for i in facts.issues
        if i.state == "open"
        for c in (from_issue_claim(c) for c in i.claims)
        if c.signer == signer
    ]
    closed = {h.key for h in facts.stale_in_progress if any(c.signer == signer for c in h.claims)}
    held += [
        (h.key, c)
        for h in facts.stale_in_progress
        if h.key in closed
        for c in (from_issue_claim(c) for c in h.claims)
        if c.signer == signer
    ]
    if not held:
        console.print(f"facts show no claim of {signer}; nothing to retire", markup=False)
        return
    fresh = [(k, c) for k, c in held if not stale(c, now)]
    if fresh and not force:
        _fail(
            f"{signer} still refreshes: "
            + "; ".join(
                f"{k} (batch {c.batch}, heartbeat {c.heartbeat.isoformat()})" for k, c in fresh
            )
            + " is fresh. Nothing written; --force retires it anyway"
        )
    for k, c in held:
        console.print(f"release {k} (batch {c.batch}) from {signer}", markup=False)
    if not yes:
        console.print("nothing written; re-run with --yes to retire it", markup=False)
        return
    failed: list[str] = []
    released: set[str] = set()
    for k, _ in held:
        owner_repo, number = _repo_of(env, k)
        try:
            client = env.client(owner_repo)
            # Closed in facts, and still closed now: an issue reopened since collect keeps
            # `fr:in-progress`, since its run may be live again (R1).
            unlabel = k in closed and _still_closed(client, owner_repo, number)
            cw.release(
                client,
                owner_repo,
                number,
                me=env.me,
                now=now,
                trusted=env.trusted(owner_repo),
                of=signer,
                allow="any" if force else "stale",
                unlabel=unlabel,
            )
        except UnsupportedForgeOperation as exc:
            _forget_claims(target, signer, released)  # those already released stay so
            _fail(str(exc))
        except cw.ClaimError as exc:
            failed.append(f"{k}: {exc}")
            continue
        except FORGE_ERRORS as exc:
            failed.append(f"{k}: {exc}")
            continue
        released.add(k)
        console.print(f"released {k}", markup=False)
    _forget_claims(target, signer, released)
    if failed:
        _fail("these were not released; re-run to complete: " + "; ".join(failed), code=1)
    console.print(
        f"retired {signer}; `fr triage claim sync --yes` claims the members a batch owes",
        markup=False,
    )


def _still_closed(client: Any, repo: str, number: int) -> bool:
    """Whether the forge shows *repo*#*number* closed now (a FORGE_ERRORS read raises)."""
    return str(client.view_issue(repo, number).get("state") or "").upper() == "CLOSED"


def _forget_claims(target: Path, signer: str, keys: set[str]) -> None:
    """Drop *signer*'s claims on *keys* from the stored facts (post-merge truth R6): facts
    record only un-released claims, so this is what a fresh collect would write, and the
    next `check` and `claim sync` read the retired scope as gone with no collect between.
    The facts are re-read here, not taken from the command's start: a collect that ran
    meanwhile is not undone. `facts.json` is host-local state (never a state-ref file),
    written atomically; an unreadable one is left alone."""
    if not keys:
        return
    try:
        facts = load_facts(target / "facts.json")
    except TriageError:
        return
    issues = [
        i.model_copy(update={"claims": [c for c in i.claims if c.signer != signer]})
        if i.key in keys
        else i
        for i in facts.issues
    ]
    # A closed hit with no claim left was settled (both labels off): it leaves the set.
    closed = [
        h.model_copy(update={"claims": [c for c in h.claims if c.signer != signer]})
        if h.key in keys
        else h
        for h in facts.stale_in_progress
    ]
    closed = [h for h in closed if h.key not in keys or h.claims]
    updated = facts.model_copy(update={"issues": issues, "stale_in_progress": closed})
    body = json.dumps(updated.to_json(), indent=2, ensure_ascii=False) + "\n"
    write_text_atomic(target / "facts.json", body)
