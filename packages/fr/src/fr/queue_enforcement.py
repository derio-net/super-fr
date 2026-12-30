"""Whether the forge enforces the merge queue's proof, or why not (spec
2026-12-batch-queue-delivery-evidence R1, §A).

A worker's green CI proves its PR head against the base CI tested; the wave merge queue
proves the combination that lands. The worker may stop at its own proof only where the forge
itself holds every landing to the queue's: `unenforced` answers that for one repo and target,
for the worker (`fr.run.ci_evidence`) and the driver (`fr.triage.wave_driver_queue`) alike.

It has three outcomes. `None`: proven. A text: a fact is false or cannot be proven (a hidden
bypass list, a malformed reply, a forge that cannot answer, a private free-plan repo, which
has no rulesets), named. A forge read that failed for now raises the forge's own error: it
decides nothing, and a caller never takes it for a disproved fact.

The configuration facts are judged before the first forge read. Classic branch protection
does not count: its administrator exemption is in none of these reads. Pure given the client:
no git, no command module, no console.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from fr.triage.model import QueueBlock, TriageConfig

MALFORMED_RULES = "the forge's answer for the target's rules is malformed"
ABSENT_OR_IGNORED = (
    "fr may use no `queue:` block of the repo's .fr/triage.yaml: it is absent, or ignored "
    "because the repo's configuration branch is not protected"
)


@dataclass(frozen=True)
class Enforcement:
    """`unenforced`'s answer for one repo as the driver read it this pass (R7): `proven`,
    `lapsed` with the fact (*why*), or `unread` with the cause of the failed read. An answer
    nobody filled is `unread`: a fact never asked for is not proven."""

    state: Literal["proven", "lapsed", "unread"] = "unread"
    why: str = "not read this pass"


def failed_for_now(exc: BaseException) -> bool:
    """Whether *exc*, or any cause under it, is a git read, a protection read or a fetch of the
    configuration tip that failed: it decides nothing (R1). A reader wraps one in a plain
    `SettingsError` or `TriageError`, so the type alone does not say. The worker and the driver
    both ask this, so one failure is not pending for one and a disproved fact for the other."""
    from fr.config.protection import ProtectionReadError, UncheckedTipError
    from fr.git import GitUnavailableError
    from fr.triage.gitseam import GitError

    failed = (GitError, GitUnavailableError, ProtectionReadError, UncheckedTipError)
    cause: BaseException | None = exc
    while cause is not None and not isinstance(cause, failed):
        cause = cause.__cause__
    return cause is not None


def unenforced(
    client: Any,
    repo: str,
    base: str,
    block: QueueBlock | None,
    versioned: bool,
    gates: Sequence[str],
    default: str,
) -> str | None:
    """Why the forge does not hold *repo*'s landings onto *base* to its merge queue's proof,
    None when it does. *block* is the repo's `queue:` block as its configuration space's
    reviewed tip has it (None: absent), *versioned* whether `.fr/triage.yaml` declares a
    `version:` block, *gates* the gate checks and *default* the repo's default branch.
    A forge read that failed for now raises the forge's error."""
    why = configuration_refusal(base, block, versioned, default)
    if why is not None:
        return why
    from fr.gh import GhError
    from fr.ghclient import UnsupportedForgeOperation
    from fr.real_ghrestclient import _plan_lacks_rulesets

    try:
        rules = client.branch_rules(repo, base)
    except UnsupportedForgeOperation as exc:
        return f"the {exc.backend} forge cannot show {base}'s rules"
    except GhError as exc:
        if _plan_lacks_rulesets(exc):
            return (
                f"{repo} is a private repository on GitHub's free plan, which enforces no "
                "ruleset (HTTP 403)"
            )
        raise
    except ValueError:  # the reply is not JSON, as `fr.config.protection` reads one
        return MALFORMED_RULES
    counted = _counted(rules, base, gates)
    if isinstance(counted, str):
        return counted
    for ruleset_id in sorted(counted):
        why = _ruleset(client, repo, ruleset_id)
        if why is not None:
            return why
    return None


def configuration_refusal(
    base: str, block: QueueBlock | None, versioned: bool, default: str
) -> str | None:
    """`unenforced`'s configuration facts alone, which need no forge read: a caller asks them
    before it reads anything else from the forge (the gate set) for `unenforced`."""
    if not default or base != default:
        return f"the PR targets {base}, not the default branch {default or '(unread)'}"
    return block_refusal(block, versioned)


def block_refusal(block: QueueBlock | None, versioned: bool) -> str | None:
    """The configuration facts that need neither a clone nor the forge (the repo's `queue:`
    block as collected): a caller asks them before it reads anything at all, so a repo with
    no queue costs no read."""
    from fr.triage.queue_exec import queue_refusal

    if block is None:
        return "the repo's .fr/triage.yaml has no `queue:` block"
    if block.ci != "push":
        return f"`queue.ci` is {block.ci or 'unset'}, so the queue runs no CI on combinations"
    if block.land != "push":
        return "`queue.land: merge` has the forge judge each PR's own head, not the combination"
    why = queue_refusal(block, ci_none=False, versioned=versioned)
    return None if why is None else f"the queue refuses its configuration: {why}"


def config_lapse(config: TriageConfig) -> Enforcement | None:
    """`block_refusal` of a repo's collected configuration as the driver's answer (R7):
    `lapsed` with the fact, None when the rest is for the clone and the forge to prove. Collect
    drops the block of an unprotected configuration branch, so an absent one may be either."""
    if config.queue is None:
        return Enforcement("lapsed", ABSENT_OR_IGNORED)
    why = block_refusal(config.queue, config.version is not None)
    return None if why is None else Enforcement("lapsed", why)


def _counted(rules: object, base: str, gates: Sequence[str]) -> set[int] | str:
    """The rulesets that supply a rule R1 counts (a force-push block, a strict rule requiring a
    gate), or why the rules do not enforce the queue's proof."""
    from fr.config.protection import blocks_force_push

    if not isinstance(rules, list) or not all(
        isinstance(r, dict) and isinstance(r.get("type"), str) for r in rules
    ):
        return MALFORMED_RULES
    if any(r["type"] == "merge_queue" for r in rules):
        return f"{base} requires a forge merge queue, which lands what the wave queue did not test"
    if not blocks_force_push(rules):
        return f"no rule blocks force-pushes to {base}"
    if not gates:
        return "no gate check is named, so no rule can require one"
    checks: list[tuple[dict[str, Any], set[str], bool]] = []
    for rule in rules:
        if rule["type"] != "required_status_checks":
            continue
        params = rule.get("parameters")
        named = params.get("required_status_checks") if isinstance(params, dict) else None
        strict = (
            params.get("strict_required_status_checks_policy") if isinstance(params, dict) else None
        )
        if (
            not isinstance(named, list)
            or not isinstance(strict, bool)
            or not all(isinstance(c, dict) and isinstance(c.get("context"), str) for c in named)
        ):
            return MALFORMED_RULES
        checks.append((rule, {c["context"] for c in named}, strict))
    counted = [r for r in rules if r["type"] == "non_fast_forward"]
    for gate in gates:
        naming = [(rule, strict) for rule, names, strict in checks if gate in names]
        if not naming:
            return f"no rule on {base} requires the gate check {gate}"
        if not any(strict for _, strict in naming):
            return f"{base} requires {gate} without the strict policy, so a stale head can merge"
        counted += [rule for rule, strict in naming if strict]
    ids = [r.get("ruleset_id") for r in counted]
    if not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        return MALFORMED_RULES
    return {int(i) for i in ids if isinstance(i, int)}


def _ruleset(client: Any, repo: str, ruleset_id: int) -> str | None:
    """Why ruleset *ruleset_id* may not count (not active, or a bypass list that is not
    empty, hidden or malformed), None when it is active and nobody may bypass it."""
    from fr.gh import GhError
    from fr.ghclient import UnsupportedForgeOperation

    try:
        reply = client.ruleset(repo, ruleset_id)
    except UnsupportedForgeOperation as exc:
        return f"the {exc.backend} forge cannot show ruleset {ruleset_id}"
    except GhError as exc:
        if "HTTP 404" not in f"{exc} {getattr(exc, 'stderr', '') or ''}":
            raise
        return f"ruleset {ruleset_id} cannot be read with this token (HTTP 404)"
    except ValueError:  # not JSON
        reply = None
    if not isinstance(reply, dict) or not isinstance(reply.get("enforcement"), str):
        return f"the forge's answer for ruleset {ruleset_id} is malformed"
    name = (
        f"ruleset {ruleset_id} ({reply['name']})"
        if isinstance(reply.get("name"), str)
        else (f"ruleset {ruleset_id}")
    )
    if reply["enforcement"] != "active":
        return f"{name} is not active (enforcement: {reply['enforcement']})"
    if "bypass_actors" not in reply:
        return f"{name}'s bypass list is hidden from this token, so it cannot be proven empty"
    actors = reply["bypass_actors"]
    if not isinstance(actors, list):
        return f"the forge's answer for ruleset {ruleset_id} is malformed"
    if actors:
        return f"{name} lets {len(actors)} actor(s) bypass it"
    return None
