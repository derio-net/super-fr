"""What `batch dispatch` and `batch adopt` check before they write anything (spec
2026-11-28-arch-triage-ports R7, #1520 step 5).

The intake and claim refusals, the tracking gate, the run item's identity for a runner's
preflight, and the one append-an-event helper. Each one that refuses or prints takes
`ports: DriverPorts` first (R5): its console, its exit, its clock and its checkout come from
the command layer through it, so this module imports no command module, no `fr_dispatch`
and no `typer` (R8; `tests/unit/test_triage_driver_layering.py`).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from fr.ghclient import UnsupportedForgeOperation
from fr.models import (
    ModelsError,
    default_models_path,
    load_models,
    repo_models_path,
    resolved_config,
)
from fr.services import ServicesError
from fr.triage.batch import batch_item_id, batch_workflow
from fr.triage.claim_sync import ClaimOp, execute
from fr.triage.claims import held_line, held_map, held_members
from fr.triage.errors import ConfigError
from fr.triage.intake import NOT_COLLECTED, rejected_members, rejection_line
from fr.triage.model import DispatchEvent, normalize_key

if TYPE_CHECKING:
    from fr.ghclient import GhClient
    from fr.triage.claim_sync import ClaimEnv
    from fr.triage.model import Batch, Facts, Judgements, Launch
    from fr.triage.wave_driver_ports import DriverPorts


def _host_of(facts: Facts, owner_repo: str) -> str:
    """The forge host of *owner_repo*, from any collected issue URL there."""
    for i in facts.issues:
        if i.repo == owner_repo and (host := urlparse(i.url).hostname):
            return host
    return "github.com"


def _replace(batches: list[Batch], new: Batch) -> list[Batch]:
    return [new if b.id == new.id else b for b in batches]


def _find(ports: DriverPorts, batches: list[Batch], batch_id: str) -> Batch:
    wanted = batch_id.lower()
    for b in batches:
        if b.id == wanted:
            return b
    ports.fail(f"no batch {batch_id!r} in judgements.yaml")


def _orchestrator(repo_root: Path | None) -> Callable[[str], str | None]:
    """The `resolve_launch` orchestrator rung (spec 2026-09-27-triage-batch-launch
    §A): the ORCHESTRATOR tier binding for a harness, repo-over-user, read from
    *repo_root*'s own `.fr/models.yaml` (the checkout the run will
    work in, not the dispatcher's cwd) when one is known."""
    try:
        repo_cfg = load_models(repo_models_path(repo_root)) if repo_root else {}
        user_cfg = load_models(default_models_path())
    except ModelsError as exc:
        raise ConfigError(str(exc)) from exc
    config = resolved_config(repo_cfg=repo_cfg, user_cfg=user_cfg)

    def resolve(harness: str) -> str | None:
        return config.get(harness, {}).get("orchestrator")

    return resolve


def _with_runner(batch: Batch, to: str | None) -> Batch:
    """*batch* with `--to` as its launch runner, when given."""
    if not to:
        return batch
    return batch.model_copy(update={"launch": batch.launch.model_copy(update={"runner": to})})


def _refuse_held(ports: DriverPorts, env: ClaimEnv, keys: Iterable[str], what: str) -> None:
    """Exit 2, nothing written, when another scope holds any of *keys* (R5, R6)."""
    found = held_members(keys, held_map(env.facts, env.me))
    if found:
        now = ports.now()
        ports.fail(
            f"{what}: another triage scope holds "
            + "; ".join(held_line(k, h, now) for k, h in found)
        )


def _refuse_rejected(
    ports: DriverPorts,
    batch: Batch,
    facts: Facts,
    what: str,
    judgements: Judgements | None = None,
) -> None:
    """Exit 2, before anything is written or claimed, when *batch* holds a member intake
    rejects (triage-intake R5, R6): an outside author's issue no operator has admitted, or one
    collect did not read. With *judgements* (create, edit), refuse unjudged members
    before inspecting live issues, just as the save would."""
    rejected = rejected_members(batch, facts)
    if judgements is not None:
        judged = {normalize_key(k) for k in judgements.issues}
        rejected = [(k, why) for k, why in rejected if why != NOT_COLLECTED or k in judged]
    if rejected:
        ports.fail(f"{what}: {rejection_line(rejected)}")
    if judgements is not None:
        unjudged = [k for k in batch.ids if normalize_key(k) not in judged]
        if unjudged:
            ports.fail(f"{what}: members {unjudged} are not judged")


def check_member_issues(batch: Batch, facts: Facts, client_for: Callable[[str], GhClient]) -> None:
    """Create/edit only: after local admission and privacy, before any write."""
    from fr.epic.guards import admission_refusal
    from fr.triage.batch import batch_repo
    from fr.triage.errors import TriageError

    repo = batch_repo(batch, facts)
    if repo is None:
        raise TriageError(f"cannot identify {batch.repo_name} in this scope")
    client = client_for(repo)
    config = facts.config_for(repo)
    for key in batch.ids:
        number = int(key.rpartition("#")[2])
        if why := admission_refusal(client, repo, number, config=config, viewer=facts.viewer):
            raise TriageError(why)


def _tracking_gate(
    ports: DriverPorts, checkout_path: Path | None, owner_repo: str, *, yes: bool
) -> None:
    """R6: dispatch marks issues taken and cancel withdraws them (gh#803), so a
    repo with `tracking: {type: none}` refuses `--yes` (exit 2) before the first
    forge call; a dry run only warns. `merge` is not gated: it writes no issue.
    Strict: a malformed tracking block refuses too. With `--yes` the clone must
    open AND be the batch's repo (`open_checkout`), on `--repair` as well, so
    the declaration read is the target repo's and never another clone's. A dry
    run warns when `--yes` would be refused for the clone (R11)."""
    if yes:
        checkout = ports.open_checkout(checkout_path, owner_repo)
    else:
        reason = ports.checkout_refusal(checkout_path, owner_repo)
        if reason is not None:
            ports.console(
                f"warning: --yes would be refused — {reason}; pass --checkout "
                f"<path to a clone of {owner_repo}>",
                markup=False,
                soft_wrap=True,
            )
            return
        checkout = ports.make_checkout(checkout_path)
    from fr.settings import require_forge

    try:
        # A dispatch marks its issues taken with a label and a marker comment.
        require_forge(checkout.path, "labels")
        require_forge(checkout.path, "comments")
    except ServicesError as exc:
        if yes:
            ports.fail(str(exc))
        ports.console(f"warning: --yes would be refused — {exc}", markup=False, soft_wrap=True)


def refuse_workflow_release(ports: DriverPorts, facts: Facts, repo: str) -> None:
    """Refuse before any work starts, including a manual dispatch or adoption."""
    if why := facts.release_refusal(repo):
        ports.fail(f"{repo}: {why}; nothing written")


def _placement_gate(
    ports: DriverPorts, checkout_path: Path | None, owner_repo: str, *, yes: bool
) -> None:
    """Spec 2026-12-09-gates-and-queue R30: the batch engine serves only a repo off the
    `repo` placement. A clone read as `repo`, or one whose placement cannot be read, refuses
    (exit 2) before the first forge call, dry run or not. A dry run whose clone `--yes` would
    refuse anyway reads no placement (the tracking gate warned)."""
    from fr.triage import placement_gate

    if yes:
        checkout = ports.open_checkout(checkout_path, owner_repo)
    elif ports.checkout_refusal(checkout_path, owner_repo) is not None:
        return
    else:
        checkout = ports.make_checkout(checkout_path)
    why = placement_gate.refusal(owner_repo, placement_gate.read_placement(checkout.path))
    if why is not None:
        ports.fail(f"{why}; nothing written")


def _probe(ports: DriverPorts, owner_repo: str, batch: Batch, launch: Launch) -> Any:
    """The run item's identity alone, for `preflight` / `existing_dispatches`."""
    return ports.work_item(
        id=batch_item_id(owner_repo, batch.id),
        unit="run",
        workflow=batch_workflow(batch),
        repo=owner_repo,
        parent=None,
        inputs=(),
        payload={"harness": launch.harness, "model": launch.model},
        tracking=None,
    )


def _with_event(judgements: Judgements, batch: Batch, event: DispatchEvent) -> list[Batch]:
    """The batches *judgements* will hold once *event* is appended to *batch*: what
    `dispatch`, `dispatch --repair` (recording a missing event) and `adopt` write."""
    return _replace(judgements.batches, batch.model_copy(update={"events": [*batch.events, event]}))


def _withdraw_unowed(ports: DriverPorts, env: ClaimEnv, batch: Batch, posted: list[str]) -> None:
    """A wave-less batch owes no claim until it is dispatched (R3): when its dispatch did
    not happen, withdraw the markers this call posted. Best effort: a failure here leaves
    them to `claim sync`, which releases own claims no batch owes."""
    if batch.wave is not None or not posted:
        return
    try:
        execute(env, [ClaimOp("release", k, batch.id) for k in posted], ports.now())
    except UnsupportedForgeOperation:
        pass


def _claim_for_dispatch(ports: DriverPorts, env: ClaimEnv, batch: Batch) -> list[str]:
    """Claim every member for *batch* before its launch (R3, R4); the keys whose marker
    this call posted. A member held elsewhere refuses the batch (exit 2) and a failed
    write exits 1, both with nothing launched.

    Every member goes through the forge, including those facts show already claimed for
    *batch* (p1-r4): facts are as old as the last collect, and a claim taken over since
    must stop the launch. `claim` re-reads, reports Held, or rewrites the own marker in
    place (a fresh heartbeat)."""
    ops = [ClaimOp("claim", k, batch.id) for k in batch.ids]
    if not ops:
        return []
    try:
        result = execute(env, ops, ports.now())
    except UnsupportedForgeOperation as exc:
        ports.fail(str(exc))
    posted = [op.key for op, done in result.done if done.action == "posted"]
    if result.held or result.failed:
        _withdraw_unowed(ports, env, batch, posted)
    if result.held:
        now = ports.now()
        ports.fail(
            f"batch {batch.id!r} cannot be dispatched: another triage scope holds "
            + "; ".join(held_line(h.key, h.holder, now) for h in result.held)
            + ". Nothing was launched."
        )
    if result.failed:
        ports.fail(
            f"batch {batch.id!r}: these claims were not written, so nothing was launched; "
            "re-run to complete: " + "; ".join(f"{op.key}: {why}" for op, why in result.failed),
            code=1,
        )
    return posted
