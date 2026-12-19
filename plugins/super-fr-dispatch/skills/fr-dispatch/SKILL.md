---
name: fr-dispatch
description: >
  Queue a plan's phases to a runner (`fr apply --to <runner>`) and reconcile its GitHub Issues. Use when:
  "dispatch this plan", "send to a runner", "create issues from plan", "sync plan to GitHub".
---

# fr-dispatch

Wraps the `fr apply` CLI. The single command renders the plan, observes GitHub state,
diffs, and emits the mutations needed to bring GitHub in line with the plan. Works for
first-time creation, incremental updates, and ongoing reconciliation — there's no
separate "first dispatch" verb in v2.

## v3: tracking vs queue

Plain `fr apply` is TRACKING-ONLY (attribute labels, no queue lifecycle). Queueing is
explicit: `fr apply <dir> --to cncd --yes` adds `fr:ready` + `runner:cncd`, validates the
runner against the `fr.runners` registry, refuses a runner that takes no `phase` unit (a
hand-labelled Issue fails the tick as `unit_mismatch`), and enforces the reachability gate.
Under `repo` the runner choice lives ON THE ISSUE as labels and mixing runners per phase is
legal; under quiet the dispatch pin binds ONE runner to the whole plan, and a fresh apply to
another runner re-pins and replaces it. `fr undispatch` dequeues.

## Pre-flight (mandatory)

1. **Audit first, with the read-only verb:** `fr status <plan-dir>` — safely allowlistable,
   never mutates. Read the header line (created date + age, tick counts, dispatch state)
   and the per-phase table. A locally-complete plan shows "would refuse create"; if it is
   genuinely done, run `fr archive <plan-dir>` instead of dispatching. Spec rows
   Unreachable for plans that exist locally = stale refs — `fr repair --yes` normalizes them.
2. **Never-dispatched plan? Search the target repo for evidence the work already landed**
   (the stoa incident: 0/59 steps ticked, but 15 merged PRs and the deliverable tree
   existed). List the merged PRs matching the plan/spec slug, and read the file at each
   deliverable path, on the target's forge (on GitHub:
   `gh pr list --repo <target> --state merged --search "<slug>"` and
   `gh api repos/<target>/contents/<path>`). Evidence found → STOP and reconcile with the
   operator; do not dispatch.
3. For `--to` under quiet, push the plan and its spec together to `fr` and run
   `git fetch origin` in both checkouts (the default branch, `fr` and `fr-config`). Use the
   plan id or its folder; a local change must be pushed first. Quiet dispatch also needs a
   merged **dispatch pin** (below). Stealth refuses `--to`. Under `repo`, the plan and its
   spec MUST be merged to the default branch: the CLI refuses with exit 2 otherwise,
   listing the unreachable paths. Open a PR for spec+plan and merge it first; the dispatch
   and writeback are then a separate (small) PR — see step 5.

If `git remote set-head origin --auto` was never run here, `fr apply --yes` says so first.

**Announce at start:** "I'm using fr-dispatch to reconcile this plan via `fr apply`."

## Procedure

1. **Preview** (dry-run is the default). For queueing, add the same
   `--to <runner>` to the preview and the approved command in step 3:
   ```bash
   fr apply <plan-dir>
   ```
   The output lists the mutations `fr apply --yes` would perform: ensure-labels, create
   Issue, edit labels, edit body, set state.
2. **Present the preview to the operator verbatim.** Ask: *"Proceed? (yes/no)"*
3. **On approval:**
   ```bash
   fr apply <plan-dir> --yes
   ```
4. **Relay the Issue URLs** from the apply output (`created:` block).
5. **Check the writeback.** Under quiet, `--to` commits and pushes new tracking URLs on
   `fr` itself; on a publication error, fix the reported problem and retry the same
   command (it checks for issues already created). Never commit them on the product
   branch. Under `repo`, `fr apply --yes` stages `tracking_issue` into each affected
   `<plan>/<NN>.yaml`: commit and push (or open a PR) so the bridge sees the URLs on its
   next tick. Subject `fr apply: persist tracking_issue for <plan>`; **body: list the
   created Issue URLs** — the `fr undispatch` trail when a dispatch turns out wrong.
6. **On refusal, stop.** Wait for instructions. Machine-readable: `--format json`.

## Quiet dispatch pins

Under quiet, the first `fr apply <plan> --to <runner> --yes` queues and creates nothing: it
proposes a pull request to `fr-config` adding `.fr/dispatch-pins/<feature>--<plan>.yaml`
and exits 2. The pin names repo, feature, plan, runner, phases, the `origin/fr` commit, each
phase's tracker there, the author whose issues may track untracked phases, and a digest of
the spec and execution inputs; the preview shows them. Relay the pull request: a person
reviews the plan and spec **at that commit** (the bytes the runner gets) and merges it —
never approve or merge it yourself. Then `git fetch origin` and rerun; while it is open, a
rerun reuses it. A change other than step ticks, notes or completion stops dispatch until a
rerun proposes a new pin: "execution inputs changed", or "tracker changed" for a relinked or
cleared tracking issue. "not protected" or "protection is unknown" names `fr-config`: stop
and report it. The operator's part, which fr cannot check: a reviewed `fr-config` baseline,
no bypass actor, a configuration app that only opens pull requests, a human approving each pin.

## Error handling

| Exit | Meaning | Action |
|------|---------|--------|
| 0 | Success or no diff | Relay URLs (if any) |
| 2 | Usage error, completion-guard refusal (plan locally complete — `fr archive` it, or `--force` to override), legacy layout (`fr migrate dirs --yes`), or under quiet a dispatch pin proposed or refused | Paste CLI error verbatim; pick the verb it names; relay a pin pull request for review |
| 4 | Forge CLI / network failure during apply | Check the forge CLI's auth (on GitHub, `gh auth status`), retry |
| 5 | Plan parse error (`PlanSchemaError`) | Paste CLI error; inspect plan files |

## Idempotency

`fr apply` is fully idempotent: running it twice yields the same end state. Every
invocation reconciles; re-run after editing the plan to push the deltas.

## Reconciliation across the plan lifecycle

- **Phase added / edited:** `fr apply <plan-dir> --yes` updates labels and body.
- **Body enrichment:** Issue bodies embed a spec link, the plan prose (`_prose.md`) and
  the phase's `NN.yaml` (with its `state:` block) in collapsed `<details>` blocks; each
  apply re-syncs the body as steps tick.
- **Phase complete:** `state.completion.at` set projects CLOSED; `fr apply --yes` closes it.

## Integration

- Author plans: fr-plan skill · execute a phase: fr-execute skill.
- Read-only audit (allowlist-safe): `fr status <plan-dir>`.
- Spec rollups: `fr spec status [<spec>|--all]`.
- Finished plan: `fr archive <plan-dir>` (or `--all`) moves it — and its
  spec, when every row is implemented — to the archive (`fr archive` resolves where it is).
- Dispatched in error: `fr undispatch <plan-dir> --yes` closes the Issues
  (reason: not planned) and nulls the `tracking_issue` fields.
