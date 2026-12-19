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
explicit: `fr apply <dir> --to cncd --yes` adds `fr:ready` + `runner:cncd`, validates
the runner against the `fr.runners` registry, refuses up front a runner that takes no
`phase` unit (a hand-labelled Issue fails the tick as `unit_mismatch`), and enforces the
reachability gate (remote runners pull the repo; tracking-only applies never pay it).
The runner choice lives ON THE ISSUE as labels, never in plan files. `fr undispatch`
dequeues; mixing runners per phase is legal.

## Pre-flight (mandatory)

1. **Audit first, with the read-only verb:** `fr status <plan-dir>` —
   safely allowlistable, never mutates. Read the header line (created
   date + age, tick counts, dispatch state) and the per-phase table.
   A locally-complete plan shows "would refuse create"; if the plan is
   genuinely done, run `fr archive <plan-dir>` instead of dispatching.
   Spec rows Unreachable for plans that exist locally = stale refs —
   `fr repair --yes` normalizes them (File cells are bare slugs as of
   the 2026-06-06 spec-path-repair design).
2. **Never-dispatched plan? Search the target repo for evidence the
   work already landed** (the stoa incident: 0/59 steps ticked, but 15
   merged PRs and the deliverable tree existed in the target repo).
   List the merged PRs matching the plan/spec slug, and read the file
   at each of the plan's deliverable paths, on the target's forge (on
   GitHub: `gh pr list --repo <target> --state merged --search "<slug>"`
   and `gh api repos/<target>/contents/<path>`).
   Evidence found → STOP and reconcile with the operator; do not
   dispatch.
3. For `--to` under quiet, push the plan and its spec together to `fr`
   and run `git fetch origin` in both checkouts (include the default branch,
   `fr` and `fr-config`). Use the
   plan id or its folder. A local change must be pushed before dispatch.
   Stealth refuses `--to`. Under `repo`, the plan and its referenced spec
   MUST be merged to the default branch. The CLI refuses with exit 2
   otherwise, listing the unreachable paths. If you've just written the
   plan, open a PR for spec+plan and merge it before running this
   workflow. The dispatch + writeback is then a separate (small) PR —
   see step 5.

If `git remote set-head origin --auto` has never been run on
your checkout, `fr apply --yes` will tell you to run it before
anything else.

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
5. **Check the writeback.** Under quiet, `--to` commits and pushes new tracking
   URLs on `fr` itself. On a publication error, fix the reported problem and retry
   the same command; it checks for issues already created. Do not commit the
   URLs on the product branch. Under `repo`, `fr apply --yes` stages the
   `tracking_issue` line into each affected `<plan>/<NN>.yaml`.
   Commit and push (or open a PR — operator's convention) so the
   bridge's checkout can see the URLs on its next tick. Subject:
   `fr apply: persist tracking_issue for <plan>`. **Body: list the
   created Issue URLs** — the forensics/`fr undispatch` trail when a
   dispatch turns out to be wrong.
6. **On refusal, stop.** Wait for instructions.

For machine-parseable output:

```bash
fr apply <plan-dir> --format json
```

## Error handling

| Exit | Meaning | Action |
|------|---------|--------|
| 0 | Success or no diff | Relay URLs (if any) |
| 2 | Usage error, completion-guard refusal (plan locally complete — `fr archive` it, or `--force` to override), or legacy layout (`fr migrate dirs --yes`) | Paste CLI error verbatim; pick the verb it names |
| 4 | Forge CLI / network failure during apply | Check the forge CLI's auth (on GitHub, `gh auth status`), retry |
| 5 | Plan parse error (`PlanSchemaError`) | Paste CLI error; inspect plan files |

## Idempotency

`fr apply` is fully idempotent: running it twice in a row yields the same end
state. There is no separate "create then sync" workflow — every invocation
reconciles. Re-run after editing the plan to push the deltas.

## Reconciliation across the plan lifecycle

- **Phase added / edited:** `fr apply <plan-dir> --yes` updates labels and
  body for affected Issues.
- **Body enrichment:** Issue bodies embed a spec link, the plan prose
  (`_prose.md`), and the phase's `NN.yaml` — including its `state:` block —
  in collapsed `<details>` blocks. Each apply re-syncs the body as steps
  tick, so GitHub shows live progress.
- **Phase complete:** the renderer projects `state == CLOSED` once
  `state.completion.at` is set; `fr apply --yes` closes the Issue.

## Integration

- Author plans: fr-plan skill · execute a phase: fr-execute skill.
- Read-only audit (allowlist-safe): `fr status <plan-dir>`.
- Spec rollups: `fr spec status [<spec>|--all]`.
- Finished plan: `fr archive <plan-dir>` (or `--all`) moves it — and its
  spec, when every row is implemented — to the archive (`fr archive` resolves where it is).
- Dispatched in error: `fr undispatch <plan-dir> --yes` closes the Issues
  (reason: not planned) and nulls the `tracking_issue` fields.
