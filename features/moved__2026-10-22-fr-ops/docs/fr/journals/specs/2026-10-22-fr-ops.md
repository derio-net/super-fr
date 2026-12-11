<!-- fr:journal-schema=5 -->
# Journal: 2026-10-22-fr-ops

<!-- fr:journal kind=discovery scope=spec id=input-brief created=2026-10-22T06:35:05+00:00 input=true -->
### input-brief · discovery · Operator brief: gh#1220 verbatim

# gh#1220: fr ops: manual-operation blocks become checkable/runnable (status, idempotent apply, pre/post-merge batches) for the devops gate

## Problem

A plan's `# manual-operation` blocks are prose. Nothing checks them. At `deliver` and at the post-merge close-out, the operator has to work out by hand which ops are done, which are still open, and in what order to run the rest. For anything behind a `devops` (or `tester`) gate, that is exactly where runs stall or go wrong.

## Evidence (derio-net/frank#878, #887)

frank#875 shipped with eight manual ops, split between PRE-MERGE and post-merge. The operator asked for "a script I can run to either implement them or show which ones are still open and verify the ones that are done". The ad-hoc answer was `scripts/ci-budget-ops.sh`:

- `status` is read-only. It reports every op as DONE / OPEN / N/A with live evidence.
- `apply <op>` is idempotent and confirms before acting.
- `apply pre-merge` and `apply post-merge` run the ops in batches.
- Its inputs come from the change's own config, not a hard-coded list.

It paid off at once. Its live checks caught five real defects that unit tests, three review rounds and CI all missed:

1. A token-permission key that does not exist (`variables` instead of `actions_variables`). Token minting would have failed once deployed.
2. A billing SKU name that the code did not know (`Actions macOS 3-core`). The watcher would have errored on every run.
3. A webhook secret whose secret-store value was never seeded. The ExternalSecret existed, but the triggers would have rejected every delivery.
4. A GitOps app stuck "Synced" at a revision from five days earlier. The post-merge guard caught that the merge had not been applied.
5. A semantics probe that could not prove what it claimed: its branch tip never touched the filtered paths.

Writing it by hand also produced its own bugs, which a standard feature would make once and fix once:

- A plaintext secret could be left in the checkout if encryption failed.
- `sops` creation rules match the input path, so encrypting a temp file failed.
- A probe interrupted by Ctrl-C left a scratch repo behind.
- A secret read failing inside `$(…)` under `set -e` exited silently.

## Proposal: manual ops become checkable and runnable (`fr ops`)

- **Schema.** Each `# manual-operation` block gains optional, machine-runnable fields:
  - `check:` — a read-only probe; exit 0 = done, otherwise open, with a one-line reason.
  - `apply:` — idempotent automation; omitted when the op is UI-only.
  - `phase: pre-merge|post-merge`, plus `needs: [<op-id>]` for ordering.

  `commands` / `verify` stay as human prose. An op with no `check` is reported "unverifiable — manual". It is never reported as done.
- **CLI.**
  - `fr ops status [--plan <dir>] [<op-id>]` lists DONE / OPEN / N/A / UNVERIFIABLE, with evidence.
  - `fr ops apply <op-id>` runs one op.
  - `fr ops apply --phase pre-merge|post-merge` runs a batch in dependency order. It confirms per op, and stops on the first failure, naming that op.
- **Pipeline wiring.**
  - At `deliver`, the PR body's "Pre-merge verification owed" and manual-phase sections are rendered from `fr ops status`, not hand-written. A PR with OPEN pre-merge ops carries that state, and the ready checklist shows it.
  - At the close-out brief (`fr pickup --run`), the post-merge step becomes `fr ops apply --phase post-merge`, then `fr ops status`.
  - The `devops` / `tester` gate's close-out reads `fr ops status`. The gate cannot be marked walked while a gated op is OPEN.
- **Post-merge readiness.** Post-merge ops need a "merge has landed" precondition that checks a live artifact, not the forge's merge state. Example: a resource that only the merged revision creates. The GitOps tool's "Synced" status is not enough; see frank's stale-revision gotcha.
- **Helpers, so op authors don't each reinvent the dangerous parts:**
  - Read secrets live and never print them.
  - Hold plaintext only in a 0600 temp file outside the repo, removed by an exit trap. Encrypt with `sops --filename-override <target>`, and write the tracked file only after encryption succeeds.
  - Put values on the clipboard instead of stdout when a UI paste is unavoidable.
  - Clean up scratch resources with an exit trap.
  - Every probe states what it would look like if it were vacuous. The paths-filter probe failure above is the model.
- **Runbook sync.** `/sync-runbook` carries `check` / `apply` into `manual-operations.yaml`, so `fr ops status` also works for ops from earlier plans. Example: the pre-existing op behind (3), which was still pending from an older plan.

## Acceptance

- `fr ops status` on a plan lists every manual op, with live state and a reason for each OPEN.
- `fr ops apply --phase pre-merge` and `--phase post-merge` are idempotent: a second run writes nothing, and reports so.
- `deliver` renders the owed pre-merge ops from `fr ops status`, and the gated close-out refuses while one is OPEN.
- The secret helpers never leave plaintext in the repo when encryption fails. This is tested.
- The reference implementation, frank's `scripts/ci-budget-ops.sh` (in #878 and #887), is replaced by `check` / `apply` fields on that plan's ops, as the first consumer.

Refs derio-net/frank#875, derio-net/frank#878, derio-net/frank#887.

🤖 Generated with [Claude Code](https://claude.com/claude-code)


---
## Comment 1

## More evidence from the post-merge close-out (frank#888, #889, #890, #891, #892)

The close-out session for the same run (`fr pickup --run …` followed by `fr-debugging`) found more defects while it walked the Test Plan and cleared the `devops` gate. Nearly every one is an op that a script or a person called "done" which a real `check:` would have shown OPEN. They are grouped below by the `fr ops` design point each one supports.

### 1. A `check:` must exercise the consumer's identity, not the admin's

- **Grants were missing for identities other than the one that ran the op.** The new orgs were provisioned with an admin token, and the admin-run `status` showed everything green. Two other identities were still locked out:
  - The read-only delivery checker reads as its own bot user, which was not a member of the new orgs, so it got 404 on 9 of 10 repos.
  - The mirror push identity had write access in one new org but not the other, so the reconciler failed for every repo in that org.

  An op's `check:` should run *as each consumer identity*, by actually reading or writing the resource, rather than inspecting membership as an admin. Onboarding a new org should list every identity that touches it.
- **A grant was applied to one of two orgs, and the status check had the same gap.** Per-org loops in `check:` and `apply:` should be generated from one list, so they cannot drift apart.

### 2. Failures must keep their reason

- **A bare `except` turned every failure into `read-error`, with no HTTP status.** Telling "not a member" (404) from "wrong default branch" (404 on a different path) from "token scope" (403) took a debugging session. Checks, and the CronJobs they verify, should log the status code, but never forge response text, which can leak.

### 3. Don't assume a repository's shape

- **A default branch other than `main` broke two CronJobs that hard-coded `main`.** The push-sync webhook filters also match only `main`, so that repo's branch is repaired by the 15-minute reconciler rather than synced on push. Ops helpers should read `default_branch` everywhere. The ad-hoc script already did; the shipped code did not.

### 4. Provisioning side effects need guards, and an undo path

- **The mirror backfill pushed every tag.** Gitea then ran the *old, pre-gate* tag-triggered release workflows: 8 runs and 54 jobs that queued for hours and starved the shared runner. The backfill also ran ungated test workflows on old commits, which left permanent "status delivery mismatch" noise in the delivery checker.
  - A backfill `apply:` should disable Actions on the target, push only what is needed, then re-enable Actions. Pushing branches first and tags never works too.
  - Onboarding order matters: status forwarding should be live before any CI can run on the mirror.
- **Gitea 1.25 cannot cancel a queued run through its API.** Deleting a queued run returns 400, so cleanup needed the admin web UI and a person. `fr ops` should document an undo for each `apply:`, and flag any apply whose side effects have no automated undo.

### 5. An optional dependency that disables a requirement must show as OPEN

- **The notifier's Secret was declared optional ("absent means heartbeat-only").** Nothing created it, and `status` reported 0 open items. So the requirement to notify on every flip, would-flip and refusal was silently off: refusals logged before go-live were sent nowhere. It was found only by reading the watcher code during the Test Plan.
  - A `check:` must report a disabled requirement as OPEN and name the consequence.
  - It was fixed by declaring the credential as an ExternalSecret from the existing secret store, rather than having a script copy it. `fr ops` should prefer declaring a dependency to provisioning it.

### 6. Proofs must be durable and shared, not local

- **The one-off semantics proof was stored in a gitignored file in one workspace.** The close-out session, working in a different workspace, saw the op as "not proven" and had to re-run it, creating and deleting a scratch repo again. Proof evidence belongs in the run's journal or evidence store, where `fr ops status` from any checkout can read it.

### 7. State-transition ops and the guards that pin the starting state

- **A tripwire test asserted that every org ships `mode: dry-run`.** So the go-live op, a one-line config PR, also had to edit the guard. An op that changes a pinned state should ship with the guard's transition rule, for example "dry-run unless listed in a go-live allowlist". Otherwise every go-live is a surprise test failure.

### 8. Manual-phase ticks and the archive gate should come from `check:`

- **The archive was held until Phase 6, the manual ops, had its steps ticked.** The session ticked them by hand, and only for steps whose `status` passed. That is the rule `fr ops` should encode: a manual step is ticked when its `check:` passes, never by assertion, and the archive gate reads the same source.

### 9. Test Plan steps belong in the same model, with ordering and approvals

- **Of the 10 Test Plan rows, several waited on the go-live flip and several needed explicit approval** (suspending a CronJob, scaling the runner to 0, creating a GitHub issue). Recorded outcomes cannot be rewritten, so later evidence went into a journal entry.

  Each Test Plan row could be an op with these fields:
  - `needs:` for ordering, e.g. "after go-live";
  - `mutating: true`, which requires approval;
  - `undo:`;
  - a `check:` that records `--ran` or `--owed` with a reason.
- **Throwaway artifacts created during verification need guaranteed cleanup** (a probe PR and branch, a scratch repo). This is the same exit-trap helper as before.

### 10. Status should escalate when reality gets ahead of the dry run

- **During the dry run, GitHub was already refusing one org's jobs for its spending limit,** while the watcher only reported `would-flip` at 97.7%. Nobody was notified, because the notifier was off (point 5). `fr ops status`, or the feature's own status, should escalate when the condition a go-live protects against is already happening.
- **The watcher's dry-run `refused` verdict looked like a bug during close-out.** It was correct: gate PRs in other repos had not merged yet. A `check:` result should carry its reason ("refused: N repos have gate-coverage gaps — waiting on their PRs"), so the operator doesn't have to debug a correct state.

### What this means for the design

Of the 9 defects in this round, 7 were invisible to tests, review and CI, yet visible to a check that runs as the real identity against the live system. The other two were the backfill side effects and the missing undo path. That strengthens the core proposal:
- a manual op counts as done only when its `check:` passes;
- checks run as the consumer identities;
- every `apply:` declares its side effects and its undo.

🤖 Generated with [Claude Code](https://claude.com/claude-code)


---
## Comment 2

the fr ops should require an `ops` profile with the appropriate permissions. This might contain interactive steps (authorizations etc) so it needs to run on the DevOps Gate.

<!-- fr:journal kind=decision scope=spec id=q1-carrier created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q1-carrier · decision · Op carrier: both ops.yaml and fenced blocks

Round 1 Q1. Operator chose **Both**: `ops.yaml` in the plan folder is canonical; `# manual-operation` fenced blocks in step text are read for back-compat (R2).

<!-- fr:journal kind=decision scope=spec id=q2-scope created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q2-scope · decision · Scope: everything, with Test Plan split devops/tester

Round 1 Q2. Operator: "Everything but the Test Plan might need to be split into a DevOps and a Tester part ... ops must do the smoke-testing to ensure that the feature basically works but the rest might need to be redirected to the Tester Gate". Builds identities, undo/mutating, escalation, disables, durable proofs (R1, R5, R9) and the Test Plan split (R12).

<!-- fr:journal kind=decision scope=spec id=q3-frank-side created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q3-frank-side · decision · Frank migration: follow-up frank issue

Round 1 Q3: "is ci-budget-ops.sh a frank pattern? If so, then (3)". Code check: frank scripts/ holds no other *-ops.sh, a one-off. Round 2 Q4: operator chose a follow-up frank issue (R18).

<!-- fr:journal kind=decision scope=spec id=q4-ops-profile created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q4-ops-profile · decision · Ops profile: apply needs ops, status warns

Round 1 Q4. `fr ops apply` refuses outside an `ops: true` profile; `fr ops status` runs anywhere, warns, and reports missing credentials as CANNOT-VERIFY (R3, R6).

<!-- fr:journal kind=decision scope=spec id=q5-evidence created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q5-evidence · decision · Evidence lives in plan journal entries

Round 1 Q5. Append-only `op` journal entries; status reads live and archived journals for runbook ops (R7).

<!-- fr:journal kind=decision scope=spec id=q6-unverifiable created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q6-unverifiable · decision · Unverifiable ops close by operator attestation

Round 1 Q6. `fr ops attest` records answered_by operator; DONE (attested) always shown apart from DONE (checked) (R8).

<!-- fr:journal kind=decision scope=spec id=q7-devops-stage created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q7-devops-stage · decision · DevOps gate becomes an interactive pre+post merge stage

Round 1 Q7. Operator: "if there is a pre-merge ops stage, they need to run on the DevOps Gate, that must run on the ops profile. The delivering agent delivers the PR and the owed pre-merge ops and it's done. The DevOps Gate, an interactive state takes over and handles the pre/post merge ops and the merge itself. The DevOps Gate and the delivering agent delegate to the Testing Gate, if testing is owed." Deliver renders owed ops from recorded evidence and does not refuse (R13); gate:devops holds pre-merge too (R14).

<!-- fr:journal kind=decision scope=spec id=q8-helpers created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q8-helpers · decision · Helpers: generic tool-neutral fr subcommands

Round 1 Q8: "I tend towards 1 but wouldn't we be overfitting for the ops tasks frank gets? super-fr is not only about frank". Round 2 Q5: generic primitives (seal/secret/clip/scratch), sops/kubectl only in docs examples (R10).

<!-- fr:journal kind=decision scope=spec id=q9-verification created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q9-verification · decision · Verification: candidate plus a live post-merge row

Round 1 Q9. strategy candidate; one `live` row fr-ops-live-first-run for the first real ops run under an ops profile.

<!-- fr:journal kind=decision scope=spec id=q10-run-gate created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### q10-run-gate · decision · Run gate: developer; live row gated devops

Round 1 Q10 developer; Round 2 Q6: the live row carries `gate: fr-ops-live-first-run=devops` so the DevOps stage dogfoods itself.

<!-- fr:journal kind=decision scope=spec id=r2q1-engine created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### r2q1-engine · decision · DevOps stage = engine + thin skill

Round 2 Q1. `fr ops gate --run` deterministic engine plus a thin `fr-devops-gate` skill (R15, R16).

<!-- fr:journal kind=decision scope=spec id=r2q2-merge created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### r2q2-merge · decision · DevOps session merges on explicit operator confirm

Round 2 Q2. The interactive DevOps session runs the forge merge only after an explicit operator confirmation and only when pre-merge shows nothing OPEN and checks pass; the delivering agent never merges (R15).

<!-- fr:journal kind=decision scope=spec id=r2q3-testplan-tag created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### r2q3-testplan-tag · decision · Test Plan steps tagged [devops]/[tester]

Round 2 Q3. Leading step tag; untagged takes the run's gate (R12).

<!-- fr:journal kind=decision scope=spec id=model-tiers created=2026-10-22T06:35:05+00:00 decided_by=operator -->
### model-tiers · decision · No model-tier questions owed

The brainstorm brief listed unbound_tiers [] and dead_bindings/binding_offers null, so no model questions were asked.

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2026-10-22T06:35:31+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: design-risk. Round 1 Q7 moved the DevOps gate before the merge and Q2/Q8 raised the Test Plan split and helper generality; round 2 settled the stage's shape, the merge actor, the step tag, the frank side, helper generality and the live row's gate.

<!-- fr:journal kind=finding scope=spec id=sr-1 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-1 · finding [open] (reviewer: in scope) · `fr isolation exec --profile <ops>` names a flag that does not exist

R6 and §I named `fr isolation exec --profile`; exec (isolation_cmd.py:334-340) takes only --repo/--branch, and a profile is chosen at `up --profile` (isolation_cmd.py:251-255). Fix: route through an ops workspace (`up --profile <ops> --branch chore/ops-<slug> --base <ref>`, then `exec --branch`). Scope: the spec built its refusal and stage engine on a nonexistent flag.

<!-- fr:journal kind=finding scope=spec id=sr-2 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-2 · finding [open] (reviewer: in scope) · Post-merge evidence has no defined commit location, and `fr gate pass` reads the default branch

Stages 3-6 write after the merge, when direct commits to the default branch are forbidden; `fr gate pass` was to read the default branch, so stage 6 could never pass; `fr closeout outcome` writes the spec journal (closeout_cmd.py:90-94). Fix: name the post-merge branch, make gate pass read it, and define resume-after-merge. Scope: the stage as specified could not complete.

<!-- fr:journal kind=finding scope=spec id=sr-3 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-3 · finding [open] (reviewer: in scope) · Pushing pre-merge evidence to the feature branch moves the PR head after review and checks

Evidence pushes create new heads, which invalidates checks and approvals (batch_merge.py:60 HeadMovedError, :429). Fix: wait for checks on the new head, or keep evidence off the PR head. Scope: the spec's own ordering was under-specified.

<!-- fr:journal kind=finding scope=spec id=sr-4 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-4 · finding [open] (reviewer: in scope) · The devops promotion living only in the label sync makes `run_exit` readers disagree with the PR label

sync_exit_labels builds from run_exit (verification/labels.py:133,144), and run_exit is read by the ledger, fr verification, baseline and deliver. Fix: promote inside run_exit and say whether devops adds to or replaces the declared gate. Scope: the divergence came from where this spec put the promotion.

<!-- fr:journal kind=finding scope=spec id=sr-5 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-5 · finding [open] (reviewer: in scope) · A plan with only post-merge ops gets no devops gate

R13 promoted only on pre-merge ops, while apply needs an ops profile and q7 gives post-merge ops to the DevOps gate. Fix: promote on any op. Scope: a gap in this spec's gate rule.

<!-- fr:journal kind=finding scope=spec id=sr-6 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-6 · finding [open] (reviewer: in scope) · Untagged Test Plan steps in a devops-gated run fall through every stage

R14, stage 5 and stage 7 named only tagged steps, and the developer-run case was undefined. Fix: define one effective gate per step and use it everywhere. Scope: internal contradiction.

<!-- fr:journal kind=finding scope=spec id=sr-7 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-7 · finding [open] (reviewer: in scope) · The error on any other leading `[word]` breaks checkbox Test Plans and Markdown links

Existing Test Plans use `- [ ]` and `- [x]` (implemented/specs/2026-05-17-dispatch-reachability-gate-design.md:280); test_plan_steps feeds closeout, archive and debt. Fix: recognise only the two literal tags. Scope: this spec introduced the refusal.

<!-- fr:journal kind=finding scope=spec id=sr-8 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-8 · finding [open] (reviewer: in scope) · An attestation with `answered_by: operator` is refused by the journal validator

JournalEntry refuses answered_by outside resolution records (journal/model.py:276-280). Fix: carry it in body key lines. Scope: the spec relied on a refused field.

<!-- fr:journal kind=finding scope=spec id=sr-9 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-9 · finding [open] (reviewer: in scope) · `ops.yaml` self-stamps outside the artifact registry, with no migration path

validate_plan reads only _meta/NN.yaml (structure.py:130-160), an older fr ignores ops.yaml (parser.py:225-228), and kinds are enumerated only in the registry (test_tripwire_artifact_kinds.py). Fix: register an `ops` kind or bump the plan kind, and address the fr_version floor. Scope: artifact-versioning compliance belongs to this spec.

<!-- fr:journal kind=finding scope=spec id=sr-10 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-10 · finding [open] (reviewer: in scope) · Adding `op` to JournalKind widens the record kind's JournalItem.kind

record/model.py:29,132 imports the live literal, so a record carrying kind op would be unreadable by an older fr. Fix: state the record-kind decision. Scope: in, unsure (precedent).

<!-- fr:journal kind=finding scope=spec id=sr-11 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-11 · finding [open] (reviewer: in scope) · The gate exemption is per group, and R17's "writes only plan-journal entries" was false

is_exempt matches the top-level group only (trigger.py:241), and seal and gate write more than journals. Fix: gate the whole group and list what each verb writes. Scope: the spec's claim did not fit the mechanism.

<!-- fr:journal kind=finding scope=spec id=sr-12 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-12 · finding [open] (reviewer: in scope) · The ops: true scaffold path is unspecified, and re-scaffolding drops the key

Only `fr init scaffold` exists (init_cmd.py:27), with no ops option; _update_profiles_yaml replaces entries (scaffold.py:720-721); containerEnv is written only for uv profiles (:544-550). Fix: add `--ops`, preserve unknown keys, use one command name, and give the existing-profile route. Scope: the R6 precondition could not be set up.

<!-- fr:journal kind=finding scope=spec id=sr-13 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-13 · finding [open] (reviewer: in scope) · Legacy blocks and runbook entries have no phase, carry status, and the required fields were unstated

frank's required fields (repo-manual-ops.md:10) have no phase; ignoring status: done made historic ops UNVERIFIABLE and could block the gate. Fix: required vs optional fields, legacy defaults, explicit runbook selection, a meaning for legacy status. Scope: back-compat is a stated requirement.

<!-- fr:journal kind=finding scope=spec id=sr-14 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-14 · finding [open] (reviewer: in scope) · N/A, OPEN's exit code, the default plan and the runbook-op journal were undefined

No rule produced N/A, OPEN had no exit code, there was no `--plan` default, and runbook-op evidence had no destination. Fix: define each. Scope: untestable as written.

<!-- fr:journal kind=finding scope=spec id=sr-15 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-15 · finding [open] (reviewer: in scope) · seal's `{target}` substitution conflicted with atomic install

Writing to `{target}` breaks byte-identical-on-failure, and write_text_atomic is text-only (atomic.py:41-53). Fix: define the output contract. Scope: the helper's safety depended on it.

<!-- fr:journal kind=finding scope=spec id=sr-16 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-16 · finding [open] (reviewer: in scope) · Per-op TTY confirmation conflicted with exec inside `fr ops gate`, and "never the delivering agent" was untestable

The TTY path through exec was not established, and `--yes` bypassed R4's confirmations. Fix: say how confirmations travel and enforce the agent exclusion. Scope: an R4/R15 interaction.

<!-- fr:journal kind=finding scope=spec id=sr-17 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-17 · finding [open] (reviewer: in scope) · `fr pickup --run` still framed the brief as post-merge while the DevOps stage owns the merge

branch_closeout_brief (run/closeout.py:203-247) says "after the PR above has merged" and STOPs on verify-merge. Fix: replace the framing for devops runs. Scope: R16 left it contradictory.

<!-- fr:journal kind=finding scope=spec id=sr-18 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-18 · finding [open] (reviewer: in scope) · `fr gate pass --gate devops` had no PR-to-run lookup and no live/recorded rule

pass takes only --pr (gate_cmd.py:65-79), RunState has no PR field, and a live probe outside the ops profile reads CANNOT-VERIFY. Fix: fold recorded evidence only, and add a run lookup. Scope: behaviour this spec adds.

<!-- fr:journal kind=finding scope=spec id=sr-19 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-19 · finding [open] (reviewer: in scope) · Test Plan/Verification covered only the live walk; the tested-helper acceptance had no scenario

Candidate-provable behaviour (seal failure, idempotence, cycles, R14 refusal, driver hold) had no named scenario. Fix: name a scenario set. Scope: promised behaviour went untested.

<!-- fr:journal kind=finding scope=spec id=sr-20 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-20 · finding [open] (reviewer: in scope) · Context cited the wrong profile function and left the POST_MERGE_GATES change undesigned

discover_profiles globs devcontainer.json (types.py:504-506); the yaml reader is profiles_config (:509-513); the docstring and label rules needed a line. Fix: correct the citation and add a gate-vocabulary line. Scope: surfaces this spec changes.

<!-- fr:journal kind=finding scope=spec id=sr-21 created=2026-10-22T06:45:50+00:00 state=open review_scope=in -->
### sr-21 · finding [open] (reviewer: in scope) · R1's field list omitted later fields, and `vacuous_if` had no behaviour

disables, escalate and ready were missing from R1, and vacuous_if was required prose with no behaviour. Fix: list every field and make vacuous_if optional and displayed. Scope: internal inconsistency.

<!-- fr:journal kind=finding scope=spec id=sr-22 created=2026-10-22T06:45:50+00:00 state=open review_scope=out -->
### sr-22 · finding [open] (reviewer: out of scope) · gate:devops stops only the triage driver; a person can still merge on the forge

Labels never block a forge-UI merge; a required status check would. Scope: out, because labels never blocked forge merges (pre-existing exit-gates design).

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-10-22T06:45:50+00:00 -->
### spec-review-1 · review · Spec review of 2026-10-22-fr-ops-design

Dispatched fr-spec-reviewer (read-only, separate context). It checked the 14 operator decisions against R1-R18 (all honoured; q7's post-merge half was only partly honoured, see sr-5), every named surface against the code with file:line, and artifact-versioning compliance (journal 2->3 per the owed precedent is correct; the profiles claim is true; ops.yaml self-stamping was non-compliant, sr-9). 22 findings: 21 in scope, all fixed in the spec rewrite; 1 out of scope (sr-22).

<!-- fr:journal kind=finding scope=spec id=sr-1-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-1 -->
### sr-1-resolved · finding [fixed] · resolves sr-1: `fr isolation exec --profile <ops>` names a flag that does not exist

R6 now prints the ops-workspace route (up --profile/--base, then exec --branch); R15 stage 1 brings up `chore/ops-<slug>` and runs ops via `exec --branch`.

<!-- fr:journal kind=finding scope=spec id=sr-2-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-2 -->
### sr-2-resolved · finding [fixed] · resolves sr-2: Post-merge evidence has no defined commit location, and `fr gate pass` reads the default branch

All stage evidence lands on the ops branch, which is rebased onto the default branch after merge and opened as the housekeeping PR at stage 8 (with `fr archive`). `fr gate pass --run` folds the evidence in the current checkout (the ops workspace). A rerun treats a forge-MERGED PR as stage 2 done (R14, R15).

<!-- fr:journal kind=finding scope=spec id=sr-3-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-3 -->
### sr-3-resolved · finding [fixed] · resolves sr-3: Pushing pre-merge evidence to the feature branch moves the PR head after review and checks

R15: pre-merge evidence never lands on the PR head; it is committed on the ops branch, so the reviewed head and its checks stay valid.

<!-- fr:journal kind=finding scope=spec id=sr-4-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-4 -->
### sr-4-resolved · finding [fixed] · resolves sr-4: The devops promotion living only in the label sync makes `run_exit` readers disagree with the PR label

R13 and §H: the promotion lives in run_exit/Exit, and devops is added beside a declared gate, never replacing it.

<!-- fr:journal kind=finding scope=spec id=sr-5-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-5 -->
### sr-5-resolved · finding [fixed] · resolves sr-5: A plan with only post-merge ops gets no devops gate

R13 promotes on any op, of either phase.

<!-- fr:journal kind=finding scope=spec id=sr-6-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-6 -->
### sr-6-resolved · finding [fixed] · resolves sr-6: Untagged Test Plan steps in a devops-gated run fall through every stage

R12 defines the effective step gate (tag, else devops/tester by the run's effective gates, else ungated as today); R14 and stages 5 and 7 use it; §G adds `effective_step_gate`.

<!-- fr:journal kind=finding scope=spec id=sr-7-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-7 -->
### sr-7-resolved · finding [fixed] · resolves sr-7: The error on any other leading `[word]` breaks checkbox Test Plans and Markdown links

R12: only the exact `[devops]`/`[tester]` tags are recognised; any other leading bracket stays text, and the error is gone.

<!-- fr:journal kind=finding scope=spec id=sr-8-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-8 -->
### sr-8-resolved · finding [fixed] · resolves sr-8: An attestation with `answered_by: operator` is refused by the journal validator

R7/R8: the attestation is the body line `attested_by: operator`, written only from a terminal; there is no answered_by field.

<!-- fr:journal kind=finding scope=spec id=sr-9-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-9 -->
### sr-9-resolved · finding [fixed] · resolves sr-9: `ops.yaml` self-stamps outside the artifact registry, with no migration path

R17: `ops` is a registered ArtifactKind (locator plans/*/ops.yaml, version 1, validator), and self-review refuses a plan carrying ops whose fr_version floor predates fr ops.

<!-- fr:journal kind=finding scope=spec id=sr-10-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-10 -->
### sr-10-resolved · finding [fixed] · resolves sr-10: Adding `op` to JournalKind widens the record kind's JournalItem.kind

R17 and §D: op entries are written only by `fr ops`, never through a record; JournalItem.kind becomes JournalKind minus op, so the record kind is unchanged.

<!-- fr:journal kind=finding scope=spec id=sr-11-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-11 -->
### sr-11-resolved · finding [fixed] · resolves sr-11: The gate exemption is per group, and R17's "writes only plan-journal entries" was false

R17: the whole ops group, status included, is gated; each verb's writes are listed.

<!-- fr:journal kind=finding scope=spec id=sr-12-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-12 -->
### sr-12-resolved · finding [fixed] · resolves sr-12: The ops: true scaffold path is unspecified, and re-scaffolding drops the key

R6/§E: `fr init scaffold --ops` writes ops: true and FR_PROFILE; _update_profiles_yaml merges instead of replacing; an existing profile is upgraded via `--ops --force` then `fr isolation rebuild`; the command is named the same way throughout.

<!-- fr:journal kind=finding scope=spec id=sr-13-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-13 -->
### sr-13-resolved · finding [fixed] · resolves sr-13: Legacy blocks and runbook entries have no phase, carry status, and the required fields were unstated

R1 lists required vs optional fields. R2 gives LegacyOp's defaults (summary from why_manual, phase post-merge), reads legacy status: done as DONE (legacy), and limits runbook ops to an explicit selection (--runbook or needs), never the default or the R14 set.

<!-- fr:journal kind=finding scope=spec id=sr-14-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-14 -->
### sr-14-resolved · finding [fixed] · resolves sr-14: N/A, OPEN's exit code, the default plan and the runbook-op journal were undefined

R1 adds `na_if`; R3 fixes exit codes (0/1/3/2) and makes `--plan` default to the current branch's run plan, else refuse; R7 sends runbook-op evidence to the `--plan` journal and refuses a write with no plan.

<!-- fr:journal kind=finding scope=spec id=sr-15-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-15 -->
### sr-15-resolved · finding [fixed] · resolves sr-15: seal's `{target}` substitution conflicted with atomic install

R10/§F: the command writes ciphertext to `{out}` (a 0600 temp beside the target), `{target}` is a name only, and fr os.replace's the bytes on exit 0 with non-empty output.

<!-- fr:journal kind=finding scope=spec id=sr-16-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-16 -->
### sr-16-resolved · finding [fixed] · resolves sr-16: Per-op TTY confirmation conflicted with exec inside `fr ops gate`, and "never the delivering agent" was untestable

R15: confirmations are taken on the host terminal, then `exec … fr ops apply <id> --yes [--yes-mutating]`; interactive ops get a terminal; `fr ops gate` refuses non-interactive contexts (is_interactive), which keeps agents out.

<!-- fr:journal kind=finding scope=spec id=sr-17-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-17 -->
### sr-17-resolved · finding [fixed] · resolves sr-17: `fr pickup --run` still framed the brief as post-merge while the DevOps stage owns the merge

R16: devops runs get a DevOps brief (before or after merge) whose single command is `fr ops gate --run`; verify-merge, STOP and archive move into stages 3 and 8.

<!-- fr:journal kind=finding scope=spec id=sr-18-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-18 -->
### sr-18-resolved · finding [fixed] · resolves sr-18: `fr gate pass --gate devops` had no PR-to-run lookup and no live/recorded rule

R14: `--run`, else match RunState.branch to the PR head ref; folds recorded evidence in the current checkout only, never probing live.

<!-- fr:journal kind=finding scope=spec id=sr-19-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-19 -->
### sr-19-resolved · finding [fixed] · resolves sr-19: Test Plan/Verification covered only the live walk; the tested-helper acceptance had no scenario

§J names three candidate scenarios (status/apply, seal, gate-stage) covering those cases; rows get them via set-status --scenario once the plan creates them.

<!-- fr:journal kind=finding scope=spec id=sr-20-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-20 -->
### sr-20-resolved · finding [fixed] · resolves sr-20: Context cited the wrong profile function and left the POST_MERGE_GATES change undesigned

Context cites profiles_config; §H adds PRE_MERGE_HOLD_GATES beside an unchanged POST_MERGE_GATES and updates the docstring.

<!-- fr:journal kind=finding scope=spec id=sr-21-resolved created=2026-10-22T06:45:50+00:00 state=fixed resolves=sr-21 -->
### sr-21-resolved · finding [fixed] · resolves sr-21: R1's field list omitted later fields, and `vacuous_if` had no behaviour

R1 lists every field (ready, disables, escalate, na_if, interactive included); vacuous_if is optional and shown by `status --explain`.

<!-- fr:journal kind=finding scope=spec id=sr-22-resolved created=2026-10-22T06:45:50+00:00 state=open resolves=sr-22 out_of_scope=true -->
### sr-22-resolved · finding [out-of-scope] · resolves sr-22: gate:devops stops only the triage driver; a person can still merge on the forge

Out of scope: the label ledger has never blocked a forge-UI merge (spec 2026-10-14-exit-gates). R14 now says so explicitly; a required status check from `fr ops gate` would be a separate change.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-10-22T06:45:51+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  fr-ops-apply-idempotent: developer
  fr-ops-deliver-section: developer
  fr-ops-devops-gate-hold: developer
  fr-ops-evidence-attest: developer
  fr-ops-gate-stage: developer
  fr-ops-live-first-run: devops
  fr-ops-model-carriers: developer
  fr-ops-profile-guard: developer
  fr-ops-seal-no-plaintext: developer
  fr-ops-status: developer
  fr-ops-testplan-tags: developer
row_kinds:
  fr-ops-apply-idempotent: candidate
  fr-ops-deliver-section: candidate
  fr-ops-devops-gate-hold: candidate
  fr-ops-evidence-attest: candidate
  fr-ops-gate-stage: candidate
  fr-ops-live-first-run: live
  fr-ops-model-carriers: candidate
  fr-ops-profile-guard: candidate
  fr-ops-seal-no-plaintext: candidate
  fr-ops-status: candidate
  fr-ops-testplan-tags: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-10-22-fr-ops-p2 created=2026-10-22T06:48:46+00:00 -->
### phase-split-2026-10-22-fr-ops-p2 · decision · ask: apply/attest/ops profile/helpers (R4, R6, R8, R10, R11), the write side, reviewable apart from the read model

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-10-22-fr-ops-p3 created=2026-10-22T06:48:50+00:00 -->
### phase-split-2026-10-22-fr-ops-p3 · decision · ask: Test Plan gates, devops promotion, pre-merge hold, PR-body section (R12-R14)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-10-22-fr-ops-p4 created=2026-10-22T06:48:54+00:00 -->
### phase-split-2026-10-22-fr-ops-p4 · decision · ask: the DevOps stage engine, pickup brief, skill and docs (R15, R16, R18)

<!-- fr:journal kind=decision scope=spec id=tier-2026-10-22-fr-ops-p1 created=2026-10-22T06:48:57+00:00 -->
### tier-2026-10-22-fr-ops-p1 · decision · hard: P1 moves two artifact kinds (new ops kind, journal 2->3 migration) that every fr reader relies on

<!-- fr:journal kind=decision scope=spec id=tier-2026-10-22-fr-ops-p3 created=2026-10-22T06:49:01+00:00 -->
### tier-2026-10-22-fr-ops-p3 · decision · hard: P3 changes the gate vocabulary, run_exit and the triage merge hold every caller relies on

<!-- fr:journal kind=decision scope=spec id=tier-2026-10-22-fr-ops-p4 created=2026-10-22T06:49:05+00:00 -->
### tier-2026-10-22-fr-ops-p4 · decision · hard: P4 sequences a merge and evidence across branches; resume and branch handling are design judgement

<!-- fr:journal kind=finding scope=spec id=sr-22-resolved-2 created=2026-10-22T13:30:42+00:00 state=open resolves=sr-22 tracked_by=https://github.com/derio-net/super-fr/issues/1229 -->
### sr-22-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1229] · resolves sr-22: gate:devops stops only the triage driver; a person can still merge on the forge

Filed at deliver as https://github.com/derio-net/super-fr/issues/1229.

<!-- fr:journal kind=decision scope=spec id=exit-change-1 created=2026-10-22T15:42:46+00:00 -->
### exit-change-1 · decision · exit change: row fr-ops-deliver-section -> strategy candidate

restore the spec-review strategy so the operator's approved lowering is recorded as its own decision (set does not journal an unchanged line)

before: kinds ['candidate', 'live', 'none'], gates ['developer', 'devops']
after: kinds ['candidate', 'live'], gates ['developer', 'devops']

```yaml
answered_by: none
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-2 created=2026-10-22T15:43:29+00:00 -->
### exit-change-2 · decision · exit change: row fr-ops-deliver-section -> strategy none

the PR body is rendered by deliver, which no installed-CLI scenario runs; unit tests over render_pr_body and deliver's required-section check pin it in CI, and this run's own PR renders the section live; operator approved the lowering at deliver

before: kinds ['candidate', 'live'], gates ['developer', 'devops']
after: kinds ['candidate', 'live', 'none'], gates ['developer', 'devops']
lowered with an operator answer: row fr-ops-deliver-section: kind `candidate` -> `none` waits for less

```yaml
answered_by: operator
lowered:
- fr-ops-deliver-section:kind
```

<!-- fr:journal kind=owed scope=spec id=test-plan-step-1 created=2026-10-23T03:59:45+00:00 -->
### test-plan-step-1 · owed · Test Plan step 1 owed

what: [devops] Post-merge — operator-driven: with the released fr, scaffold an ops profile (`fr init scaffold --ops`) in a disposable repo (or frank, once its follow-up issue lands), write a plan with one pre-merge and one post-merge op (`check`, `apply`, `ready`, one identity), deliver a PR, and run `fr ops gate --run <id>` through every stage: pre-merge apply, the confirmed merge, `ready`, post-merge apply, the `[devops]` step, the gate pass and the housekeeping PR. Confirm a second `fr ops gate` writes nothing, and that `fr ops status` from a fresh checkout of the merged housekeeping PR shows the recorded evidence. Record the walk for `fr-ops-live-first-run`.
why: Operator-driven live walk of the full DevOps gate (pre-merge apply, confirmed merge, ready, post-merge apply, gate pass, housekeeping PR) needs a released fr carrying fr ops (only v6.0.0-rc.2 is tagged; #1228 is not yet in a release) and an operator at the merge confirmation. Tracked by matrix row fr-ops-live-first-run (walk-owed) and derio-net/frank#903 as the first real adopter.
how: fr journal resolve --scope spec --slug 2026-10-22-fr-ops --id test-plan-step-1 --state fixed --note "<evidence>"
owed_key: spec:2026-10-22-fr-ops#step1

<!-- fr:journal kind=finding scope=spec id=test-plan-step-1-resolved created=2026-10-23T04:00:42+00:00 state=open resolves=test-plan-step-1 filed_as=derio-net/super-fr#1233 -->
### test-plan-step-1-resolved · finding [filed → derio-net/super-fr#1233] · resolves test-plan-step-1: Test Plan step 1 owed

Filed at archive as derio-net/super-fr#1233; still owed until discharged.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1-2 created=2026-10-26T04:57:02+00:00 -->
### test-plan-step-1-2 · discovery · Test Plan step 1: ran

Step: Post-merge — operator-driven: with the released fr, scaffold an ops profile (`fr init scaffold --ops`) in a disposable repo (or frank, once its follow-up issue lands), write a plan with one pre-merge and one post-merge op (`check`, `apply`, `ready`, one identity), deliver a PR, and run `fr ops gate --run <id>` through every stage: pre-merge apply, the confirmed merge, `ready`, post-merge apply, the `[devops]` step, the gate pass and the housekeeping PR. Confirm a second `fr ops gate` writes nothing, and that `fr ops status` from a fresh checkout of the merged housekeeping PR shows the recorded evidence. Record the walk for `fr-ops-live-first-run`.

Evidence: Fixture PR #1 merged at 134287446e2301501269ac74a6d1b5dd84157094; pre-merge fixture-pre-merge and post-merge fixture-post-merge both returned DONE (checked). Housekeeping PR #4 merged at 8a15e2daaa9a536bc4f5899acd72eeeddaa31cf7; PR #4 source tree and clean fresh-main tree match a770ac57fca1aa79656ef09cafae59d1be94e386. No-op rerun preserved all eight completed stages, gate digest, marker inventory, PR list, and clean worktree. Published RC11 (v6.0.0-rc.11, source cc133a53b3ed6dcaa8f6e6d64e2bb8b04c6c53b8) fresh-main status returned DONE (checked) for both ops with unchanged marker hashes. Live status checks and archived op-trust-2 journal evidence are distinct; this does not claim status folds journal records. Fixture-only literal identity, not production credential/service evidence.
