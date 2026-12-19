---
fr_schema: 4
epic: metadata-off-product-branch#S5
---
# The clean-up, quiet by default, and the org rollout

Design for sub-feature S5 (derio-net/super-fr#1953) of the epic `metadata-off-product-branch`
(derio-net/super-fr#1934). The old release path and the hold's readers are removed, runner
dispatch works under quiet, `fr settings init` sets up quiet by default, a repo on `repo`
can be told once after a later opt-in release, and a committed script inventories, moves
or repairs selected repos. Split on 2026-12-09 from spec `2026-12-03-metadata-off-product-branch`, which was
reviewed as a whole (its journal holds the reviews and decisions). The requirement ids are those of the spec this one was split from, so the reviews and the plan name them correctly; an id this spec does not hold belongs to another spec of the epic.

## Background

After the switch op of S4 and three clean waves on this repo, nothing writes the hold and
quiet has carried this repo's work. Runner dispatch (`fr apply --to`) is still refused under
quiet, and `fr_dispatch.discover_plans` returns nothing without saying so (the S1 spec,
`2026-12-03-metadata-off-product-branch`, lists the audit). This spec builds on the epic's
decisions D10 (the app is optional), D19 (the org rollout script), D24 (one-way) and D27
(`queue.release: workflow` refused after the clean-up).

S4 switched and waves 31–33 closed cleanly. S6's clean layout is in force. The
operator clarified: “Some repos have already been migrated though, we'll create the script nonetheless, it may be needed for repairs. No undo after move to quiet.”
This PR builds and verifies the tooling offline; the live rollout belongs to the operator.

## Requirements

| ID | Requirement |
|---|---|
| R35 | Remove the hold readers, relay and old workflow release path. Preserve the train's guarded check and tag, daily owed check, version-request refusal, release validation, token boundary, protected tags and no-bypass CI rule. No release-app key or main push in the checker. Unstated queue release means `none`; `workflow` stays readable but refuses work for that repo with `train` and `none` as remedies (D27). |
| R39 | `fr settings init` with no flag creates the quiet switch on `fr-config` when the repo has an `origin` and its default branch holds no fr artifact and no product settings or carried configuration, and prints each setup step the repo still lacks (the app's installation, the `fr-config` rule). `--repo` writes the product file. A repo with no `origin` gets the product file, with a line that says why. A repo whose default branch already holds artifacts is refused, naming `fr placement move --to quiet`. fr never changes a repo's placement by itself: a repo with no switch stays `repo`, and the model's default does not change. |
| R40 | A repo on `repo` with an `origin` prints one deprecation notice per process naming the setup command and `fr placement move --to quiet`. Nothing is moved unasked. |
| R41 | R40's notice is in the code from this spec's last plan but is printed only when one constant says so. A later PR sets it, after: three consecutive waves on super-fr with no open issue labelled `placement-defect`, and runner dispatch works under quiet (R42). |
| R42 | Quiet dispatch requires the actual plan folder and spec from a pushed feature root on `origin/fr`, not a path match with unpushed bytes. `fr apply --to` and bridge discovery work across live roots via the view and layout without a product cursor or a bridge worktree. Discovery excludes merged roots, fails loudly on unreadable input, and keeps normal eligibility and tracking gates. Work-item refs and rendered links identify the physical ref and paths; cncd carries the spec alongside the folder. Run briefs explain fetching quiet refs. Preserve repo dispatch and stealth refusal. D28: quiet dispatch is pinned. `fr apply --to` proposes a pin on the protected `fr-config` branch naming the product repo, feature, plan, runner and the applied `origin/fr` commit with a digest of the spec and each phase's execution inputs; nothing is queued or tracked while the pin is pending. Apply, discovery and tick dispatch only when `fr-config` is enforced (re-read each tick), its pin matches, and the inputs on `origin/fr` still equal the pinned ones; fr's own progress fields (step state, completion, tracking issue, plan-edit notes) may change. A missing, legacy, unreadable or mismatching pin fails closed until a fresh apply; workers get the bytes read at the pinned commit. Enforcement shows a rule, not who reviewed a tip: the operator keeps a trusted baseline, no bypass actor, the configuration app opening PRs only and a human approving each pin. |
| R49 | A committed script, `scripts/fr-adopt-quiet.py`, takes org names as arguments and holds none. It lists each org's repos, keeps those that are fr-enabled by the hooks' test, read from the default branch and from the placement switch on `fr-config`, and prints one line per repo with its state: `repo`, quiet, without the app (which is optional), missing the `fr-config` rule, blocked (with each blocker of R44 and each open branch that carries artifacts), or archived or unreadable. It writes nothing without `--yes`. |
| R50 | With `--yes` the script runs, for each repo the operator selects, in a clone it keeps between runs: `fr placement move --to quiet` (R43a) for a repo that holds artifacts, product settings or carried configuration, or `fr settings init` for one with none of those inputs; the applicable setup of R23; and it opens the removal PR itself if owed. When the move pauses on a configuration PR, the script says so and goes on to the next repo. It stops at the first refusal of a repo, says which step refused, and goes on to the next repo. A second run skips every step already done. Its clones, its plan and its log are written outside every repo, and no org or repo name reaches a committed file. The rollout is an op of the last plan: `fr ops apply` runs the script with the terminal attached, and the script asks for the org names there. |

For R39, existing fr inputs include configuration the native move carries (for example
`.fr/ci.yaml` even without settings); refuse automatic initialization rather than strand
it. Leave unrelated files alone. R42 uses the existing queue boundary: apply publishes
tracking and runner labels, then a later bridge tick sends eligible items. Tracking URLs
must reach the placement durably; refuse before creating issues if writeback is unavailable.
An interrupted publication names its recovery; do not dispatch before publication or
create duplicate issues on retry. Both apply and discovery must establish that a root is
live, not merely lacking close-out: exclude merged roots (including squash/rebase) and
refuse indeterminate history or forge evidence before mutation or dispatch.

R49/R50 apply to mixed inventories. An already healthy quiet repo is a no-op, including
one without an app. Installation is optional and separate from rule repair. Repair only a
selected, understood gap (such as missing protection after explicit tip review). Resume an
interrupted move only from corroborated state in the correct clone, including a pause on
a configuration PR or an outstanding removal PR. Never remigrate a quiet repo or reverse
a switch. Leave unknown, ambiguous, blocked or unreadable states untouched; name the
step and continue. Selection is explicit, never implied by `--yes`. A read-only preview
creates no clone, state or log. Redacted evidence uses anonymous ids, counts and fixed
reasons, including for errors. No external identities enter tracked records. An apply
with unfinished selected work returns nonzero after processing the rest, so a proof op
can be retried. Provide a one-line redacted proof summary (at most 200 characters).

## Design

**Clean-up and consumers**, after three clean waves. Its first phase removes
the workflow's old release path and the hold's readers (R35).
Dispatch under quiet (R42) is built next. Adoption is a setup a person runs once per
repo (spec `2026-12-09-quiet-cutover` R23). R40's notice waits for R41. Last, the operator runs R49's script with the
org names, as an op of this plan. Its steps: a run with no `--yes` to read the list;
a run with `--yes` on the repos chosen. In step 2 authorize an optional app separately
per repo or decline it. Rule repair alone must never change app configuration. Refusal
stops that repo, including later setup steps. A move remains pending until configuration
and any removal PR have landed and the default branch and quiet setup corroborate it.

## Design shape

```
packages/fr/src/fr/
  workflow/reachability.py     ~ quiet: pushed feature root on origin/fr (R42)
  commands/apply_cmd.py, render.py  ~ queue pushed inputs, publish tracking, link fr
  commands/settings_cmd.py     ~ default to quiet only on fresh remote init (R39)
  settings                     ~ unchanged repo default, notice switch off (R40, R41)
  triage/, commands/gate_cmd.py ~ refuse workflow per repo, guide to train or none
  release_status.py, commands/release_cmd.py  - hold decisions
packages/fr-dispatch/src/fr_dispatch/
  __init__.py (discover_plans), reachability.py   ~ feature roots on origin/fr (R42)
  work_item.py, item_graph.py   ~ ref and paths from the pushed snapshot
packages/fr-cncd/src/fr_cncd/runner.py  ~ plan folder and spec from that snapshot
scripts/
  release.py                   - hold and old lifecycle; retain release_check.py dependencies
  release_check.py             ~ train validation, daily owed and protected tag
  setup-config-app.sh          ~ rules independent of app consent
  fr-adopt-quiet.py            + lists and moves the fr-enabled repos of the orgs named at run time (R49, R50)
.github/workflows/
  release.yml                  - relay and staged workflow release; keep guarded train check
```

## Verification

Offline candidate and fixture checks prove pushed bytes, tracking publication, fresh
discovery and runner payload without a product cursor or bridge worktree; new versus
existing placement and both notice states (shipped off); mixed inventory, redaction,
no-write preview, explicit selection, refusal, forward recovery and idempotent retry.
Live rollout is separate and operator-only.

strategy: candidate
- hold-readers-removed: none — CI tests the guarded train workflow, release decisions and status without a queue hold
- org-rollout-live: live — only the orgs' real repos, their app installations and their rules can show the rollout
gate: org-rollout-live=ops-post

## Test Plan

1. [ops-post] (op: org-rollout-listing) The listing accounts for every fr-enabled repo, including existing quiet installations and blockers. Record only its redacted summary.
2. [ops-post] (op: org-rollout) (rows: org-rollout-live) Authorize each optional app separately or decline it. Resume after configuration and removal PRs land. Every selected repo is confirmed quiet with its rule, no product artifacts or pending work, and app changes only where chosen. No unselected repo changed. A second apply completes without changes. Record only a redacted summary including the app choice and completion counts.

## Out of scope

- Removing the `repo` placement. It stays for a repo with no `origin` and is only
  deprecated elsewhere.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-07-cleanup-and-default | `derio-net/super-fr` | `2026-12-07-cleanup-and-default` | `2026-12-07-gates-and-queue`, its switch op and three clean waves |
