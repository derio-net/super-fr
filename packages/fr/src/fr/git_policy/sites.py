"""Every remote write fr makes, and how it honours `git.push` and `git.pr` (spec
2026-11-30-push-settings-gate R9, Design §G).

`WRITE_SITES` maps each function under `packages/*/src` that runs `git push`, and each
function that calls a forge client's `create_pr` / `pr_create` outside the forge clients,
to its `Posture`:

- `run-ask`: approved through the run's journal (`fr.git_policy.ask`);
- `terminal-ask`: approved by the remote-write gate (`fr.git_policy.writer.RemoteWriteGate`),
  on the operator's terminal;
- `unattended-refused`: the unattended triage driver, which pushes no queue slot and lands
  nothing in a repo whose settings ask (`fr.git_policy.writer.refuse_unattended_under_ask`, R8);
- `exempt`: no product branch or product PR, for the reason it gives;
- `shared`: a primitive reached by callers that ask differently, each listed with its own
  posture.

`tests/unit/test_tripwire_product_push.py` holds the registry to the syntax tree: its keys
are exactly the sites it finds, every exempt posture has a reason, and a shared site's
callers are exactly the functions that reference it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final, Literal

PostureKind = Literal["run-ask", "terminal-ask", "unattended-refused", "exempt", "shared"]
POSTURE_KINDS: Final = ("run-ask", "terminal-ask", "unattended-refused", "exempt", "shared")

Site = tuple[str, str]
"""`(module, qualified function)`, as the tripwire names it."""


@dataclass(frozen=True)
class Posture:
    """How one write site honours `git.push` / `git.pr`. *reason* says why (required for
    `exempt`); *callers*, for `shared` only, maps each function that reaches the site to
    its own posture kind."""

    kind: PostureKind
    reason: str = ""
    callers: Mapping[Site, PostureKind] = field(default_factory=dict)


_QUEUE = (
    "the merge queue's slot pushes and atomic landing (wave-merge-queue R4, R10; no hold ref "
    "since gates-and-queue R28), run only by the unattended driver and `fr triage batch merge`, "
    "which hold a repo whose settings ask (`queue-held`) before any of them (R8)"
)

WRITE_SITES: Final[Mapping[Site, Posture]] = {
    # ---------------------------------------------------------------- the product pusher
    ("fr.git_policy.product", "push_product_branch"): Posture(
        "shared",
        "the one product-branch pusher (the placement's guards); each caller asks its own way",
        {
            ("fr.commands.push_cmd", "push_cmd"): "run-ask",
            ("fr.run.publication", "_publish"): "run-ask",
            ("fr.placement.move", "_push_product"): "terminal-ask",
            ("fr.placement.drift", "_into_outside"): "terminal-ask",
            ("fr.placement.drift", "_into_repo"): "terminal-ask",
        },
    ),
    # ---------------------------------------------------------------- run-ask
    ("fr.commands.pr_cmd", "create_cmd"): Posture(
        "run-ask", "`fr pr create` asks under git.pr: ask through the run's journal"
    ),
    ("fr.git_policy.draft", "open_draft"): Posture(
        "run-ask",
        "a schema-2 run's draft from `fr pr create`: under git.pr: ask the run-owned decision "
        "bound to the exact payload approves its one create_pr (spec 2026-12-batch-workflow-solo "
        "§C)",
    ),
    ("fr.config.change", "_forge_open_pr"): Posture(
        "run-ask",
        "a configuration change's PR: `open_change` approves it under git.pr: ask before it "
        "pushes the head (decision p2-config-pr-honours-git-pr)",
    ),
    # ---------------------------------------------------------------- terminal-ask
    ("fr.placement.move", "open_removal_pr"): Posture(
        "terminal-ask", "quiet adoption approves the verified removal draft outside any run"
    ),
    ("fr.triage.gitseam", "Checkout.publish_branch"): Posture(
        "shared",
        "a batch branch's publish",
        {("fr.triage.batch_adopt", "adopt_batch"): "terminal-ask"},
    ),
    ("fr.triage.batch_adopt", "adopt_batch._create"): Posture(
        "terminal-ask",
        "`fr triage batch adopt --yes` approves its publish and PR, the old PR's close and the "
        "old branch's deletion first, in one question (R5)",
    ),
    ("fr.commands.debt_cmd", "_push"): Posture(
        "terminal-ask", "`fr debt archive-pr --yes` approves its push first (R6)"
    ),
    ("fr.commands.debt_cmd", "_open_or_refresh"): Posture(
        "terminal-ask",
        "`fr debt archive-pr --yes` approves a PR creation first; refreshing a body is none (R6)",
    ),
    ("fr.commands.ops_gate_cmd", "OpsWorkspace.push"): Posture(
        "terminal-ask",
        "the ops branch's push, reached only through the ops gate's publish, which approves "
        "it first (`Gate.approve_remote`, R7); under quiet and stealth `Gate.publish` and "
        "`Gate.finish` push fr's artifact branch instead (`placement_writes.push_placement` "
        "-> `atomic_push(code=False)`, the exempt `_atomic_push`), ungated by design",
    ),
    ("fr.ops.gate", "archive_and_publish"): Posture(
        "shared",
        "the housekeeping PR both walkers open",
        {
            ("fr.ops.gate", "stage_8"): "terminal-ask",
            ("fr.tester.gate", "_publish"): "terminal-ask",
        },
    ),
    ("fr.triage.gitseam", "Worktree.push"): Posture(
        "shared",
        "a scratch worktree's push of an fr-owned branch",
        {
            # calls `.push` on its ops tree (an OpsWorkspace), which the tripwire's name
            # reading cannot tell from a Worktree; it approves first either way (R7).
            # Under quiet and stealth `Gate.publish` (and `Gate.finish`, from stage 3 on)
            # push fr's artifact branch instead, through
            # `fr.ops.placement_writes.push_placement` -> `atomic_push(code=False)` (the
            # exempt `_atomic_push` below; stealth pushes nothing): ungated by design, as
            # fr's own bookkeeping. Only the product-branch path, the ops branch, asks.
            ("fr.ops.gate", "Gate.publish"): "terminal-ask",
            # under quiet and stealth, the ops branch's code PR when an op changed product
            # files (spec 2026-12-03-metadata-off-product-branch R8a): approved first
            # through `Gate.approve_remote`, which stealth always sets to ask
            ("fr.ops.product_pr", "_push"): "terminal-ask",
        },
    ),
    ("fr.ops.product_pr", "_open"): Posture(
        "terminal-ask",
        "the DevOps stage's code PR from chore/ops-<slug> under quiet and stealth (R8a), "
        "approved first through `Gate.approve_remote` on the operator's terminal",
    ),
    # ---------------------------------------------------------------- unattended-refused
    ("fr.triage.gitseam", "Checkout.push_leased"): Posture(
        "shared",
        _QUEUE,
        {
            ("fr.triage.queue_exec", "build"): "unattended-refused",
            # the one atomic landing push, shared by `land_push` and the train's landing
            # (gates-and-queue R10, R35d)
            ("fr.triage.queue_exec", "push_landing"): "unattended-refused",
            ("fr.triage.queue_exec", "QueueExecutor.resume"): "unattended-refused",
            # a release-only train's slot push of its release commit (gates-and-queue R52),
            # run by the same executor pass, under the same `queue-held` refusal
            ("fr.triage.queue_release_exec", "build_release_train"): "unattended-refused",
        },
    ),
    # ---------------------------------------------------------------- exempt
    ("fr.git_policy.push", "_atomic_push"): Posture(
        "exempt",
        "pushes quiet's `fr` branch, fr's own bookkeeping; a product branch rides along only "
        "when `push_product_branch` asks for it (`code=True`), under that site's posture",
    ),
    ("fr.placement.move", "_push_fr_branch"): Posture(
        "exempt", "pushes quiet's `fr` branch, fr's own bookkeeping, never a product branch"
    ),
    ("fr.placement.move_write", "_put_aside"): Posture(
        "exempt",
        "runs no push: it only prints the `git push` commands that put an earlier placement "
        "branch aside, for the person to run",
    ),
    ("fr.placement.move", "_push_copy"): Posture(
        "exempt",
        "pushes quiet's `fr` branch: the copy that `fr placement move --to quiet` made and "
        "checked; fr's own bookkeeping, never a product branch, never forced",
    ),
    ("fr.placement.convert_run", "_push"): Posture(
        "exempt",
        "pushes the placement branch: its conversion, which `fr placement convert --yes` asks "
        "for, and an older fr's work folded into it; fr's own bookkeeping, never forced",
    ),
    ("fr.placement.quiet", "_publish"): Posture(
        "exempt",
        "pushes quiet's `fr` or `fr-config` branch (alacarte R5, R6; `write_branch_file`, and "
        "the empty `fr` of `ensure_memory_branch`), fr's own bookkeeping, never forced",
    ),
    ("fr.placement.quiet", "create_config_branch"): Posture(
        "exempt",
        "creates quiet's `fr-config` branch (S1 R10): one orphan commit of fr's configuration, "
        "never forced, refused when the branch exists",
    ),
    ("fr.settings.initialize", "publish_fresh"): Posture(
        "exempt",
        "creates quiet's `fr-config` and `fr` branches on a fresh origin (`fr settings init`, "
        "S5 R39): two orphan commits of fr's own switch and README in one atomic push, never "
        "a product branch, never forced, refused when either branch exists",
    ),
    ("fr.config.change", "open_change"): Posture(
        "exempt",
        "pushes only `fr-config-change/<kind>-<hash>` (fr's own head for a configuration PR) or, "
        "when the configuration app serves the repo, `fr-config-proposal/<kind>-<hash>` for "
        "the app's workflow to copy (R21), never a product branch; the PR it heads asks "
        "through git.pr (`_forge_open_pr`, or `open_change` before the dispatch)",
    ),
    ("fr.triage.gitseam", "seed_sandbox"): Posture(
        "exempt",
        "pushes refs into a throwaway local git dir it has just made, the release program's "
        "sandbox (gates-and-queue R56); never a remote, a product branch or a PR",
    ),
    ("fr.triage.gitseam", "push_ref_cas"): Posture(
        "exempt",
        "compare-and-swap pushes of fr's own state refs: the stealth tracking repo's branches "
        "and triage's `refs/heads/fr-triage/<scope>`; never a product branch or a PR",
    ),
}
