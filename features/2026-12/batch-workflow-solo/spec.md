---
fr_schema: 4
---
# Solo workflows, step commits and planless fixes

S3 of #1652 (D0, solo D2, D7, D12–15), #1655. A maintainer can ask for a reviewed design and stop, resume a plan, or take a fix to a draft without inventing a plan. The next session can tell what was done, who acts next, which checks remain and which revision can be used. The existing cursor selects work. No new scheduler, station binding, distributed staffing, approval authority or wayfinding. No changes to setup, maintenance, read-only tools or runner item types.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Goal, light, debug and standalone spec, plan and review work follow the same manifest and cursor. A requested stop survives restart, starts no other work or run and requires explicit continuation. |
| R2 | A new manifest declares a station for every step, group and member. Reject missing or invalid roles, incompatible execution, unsupported staffing and invalid coordinators before start. Keep capability, dependency, ordered skill, gate and evidence checks. |
| R3 | Solo is the default. One driver handles skill-only work and operator questions, dispatches every named agent in the same workspace and obtains distinct review evidence. Engine work is mechanical. An optional coordinator adds continuity and a handoff, never authority or a resident session. |
| R4 | Older shapes and cursors remain readable, resumable and auditable without guessing what ran. Changed execution terms cannot silently change an issued unit. Respect disabled and untrusted configuration. |
| R5 | Expose a versioned, read-only description of each runnable unit, ordered skills, prerequisites, evidence, attempt and wait condition. Solo and pickup use the same decision. A stale, duplicate or unproven return cannot advance the cursor. |
| R6 | Every executed unit, including immediate CLI work and phase members, ends at its own commit covering state, outputs and proof. No success, dependent work or chain past an uncommitted or unpublished required boundary. Recover publication without repeating work or claiming an uncertain effect. |
| R7 | Publish each boundary according to placement and policy. Repo publishes its feature branch, quiet publishes state alone or state and product atomically, stealth publishes tracking state on every write and never pushes product before delivery. No silent consent, metadata leak, force push or remote handoff of local-only code. |
| R8 | A state-only update outside the product branch requests no product CI. Require proof where owed, for the applicable code and base. Stale, absent, superseded, advisory or pending results never pass. Preserve explicit CI requests, local verification and delivery checks. |
| R9 | Keep debug → review → deliver. At cause confirmation require an explicit no-follow-up reason or typed operations and/or tester steps owned by this run. No artificial plan, spec, second run or free-form substitute. Every reader distinguishes proven absence from unreadable work. |
| R9a | Preserve the narrowly corroborated exception for already-delivered legacy debug batches only. Require a reviewed declaration before unfinished fixes deliver. No explicit hold is erased. |
| R10 | A human pre-merge tester step needs recorded proof for this fix before delivery completes. Both gate commands work without a plan. Render actual operations and verification owed, refuse handwritten rollout steps, support a safe preview and explain adoption correctly. |
| R11 | A pre-merge op derives one unscoped ops-pre hold on merge. Only the existing trusted pass for the applicable change clears it. Missing or corrupt evidence cannot release it. Delivery is not permission to merge. |
| R12 | Derive separate ops-post and tester units for every required instance including unscoped ones. Each needs its own fresh evidence and authoritative pass. Honour instance and landing order, trust, pinning and access even on a different host. |
| R13 | A landed dependency with post-merge operations waits for every required ops-post instance. Close-out waits for every required post-merge instance and outcome. Final release holds remain a distinct lifecycle decision. Unknown is never an empty set. |
| R14 | Hand off to existing lifecycle owners. A merged feature stays frozen. Preserve settings, permissions, privacy and approval boundaries under all placements. |

## Design

### A. Execution contract

Extend `fr.workflow.model` and `fr.workflow.check` and the three shipped shapes through the existing defaults tree, resolver and wheel sync. Keep their names and step IDs, nested phase loop and the debug journal as review target. A station is a logical role, not a harness, executable, tier, profile, access grant or bridge unit. The `run`, `phase` and `spec` decomposition and `fr_dispatch` item protocol stay intact.

```yaml
workflow: editorial
schema: 2
unit: run
staffing: solo
coordinator: {station: editor, reason: Keep the same terminology across chapters.}
steps:
  - id: critique
    kind: agent
    station: reviewer
    skill: [editorial:read, editorial:critique]
    agent: editorial:reader
    emits: [report]
```

Default `staffing` to `solo`; refuse `stations` until #1656. A `station` matches `[a-z][a-z0-9-]{0,62}`. Require `engine` only for CLI and structural groups. A nested group orchestrates iteration, with executor and tier on the executing member, not the group. A flat phase loop has the role of its executing step. A CLI needs a nonblank command and has no agent, skill or tier. Executing agent steps cannot name commands and need an agent or skills. Validate nested members too. Retain checks for duplicate IDs, cycles, dangling artifacts, invalid nesting and unsupported capabilities. Operator gates are not exit gates.

In schema 2 a CLI is top-level and non-iterating, with attempt key `step/<id>`; reject CLI members, CLI loops and operator gates anywhere in an iteration at check and execution. Test refusal before start. Loop members are agents. Flat agent loops issue one attempt per `phase/<n>` in schema 2, using the same lifecycle as grouped work without a member suffix; schema 1 keeps its existing phase bookkeeping and never invents historical attempts.

Use `product-owner` for brainstorm, `architect` for plan, `developer` for debug, implement-phase and deliver, `reviewer` for spec, combined, phase, lens and debug reviews. Keep existing named agents, tiers and binding checks. `skill` is a string or nonempty ordered list of distinct nonblank identifiers, normalized by `Step.skills` without changing the wire form. A named agent receives the ordered skills. No executing skill text as shell or installing on demand. A harness unable to load a skill or dispatch an agent reports the missing capability and holds. No pretending the driver executed a named agent. Packaging and distribution of additional skills belong to #1659.

One driver advances, applies records and relays decisions through observed gates. Named agents are children in the existing isolation. A skill-only review still needs its separate dispatch, return, findings and resolutions. Preserve lens-specific mapping. No self-review or reused dispatch. A `coordinator` requires a non-engine `station` and nonblank `reason` together. The driver takes that role and leaves a handoff at every boundary: continuity note, open decisions by logical reference and next action or explicit completion. Pickup shows it with role and reason. Otherwise no coordinator. No role grants operator, Router, approval, ready, merge or release powers.

### B. Standalone work and compatibility

Persist `stop_after` as `{step: <top-level id>}` or `{step: <group id>, phase: <positive integer>, member: <member id>}`. Add `--stop-after <step>` to `fr run start`, `adopt` and `advance`, with `--stop-phase <n> --stop-member <id>` together only for a member. IDs are opaque. Validate membership and phase against the emitted plan before accepting a member stop.

- Standalone `fr-brainstorming` starts `fr-goal` with `--driver standalone --stop-after brainstorm` or `--stop-after spec-review` for a reviewed design. `fr-plan` selects `plan` or `plan-review` for a plan or checked plan. Standalone is a question policy, not staffing.
- New `fr-review` entry skill uses the existing review disciplines. Select `spec-review` for a spec, `spec-plan-review` for light combined review with both inputs, `plan-review` for the mechanical check, `review` for a debug fix or `--stop-after implement --stop-phase <n> --stop-member review-phase` for a completed implementation. Require that review to be next and still owed. Never implement prerequisites or reopen completed work.
- Reuse the sole applicable run, setting the stop before dispatch. With no run, preview the inferred position before adopting an eligible spec or plan with the stop, refusing a skipped entry or a different next action. Debug review needs the existing debug cursor. Reject ambiguity, missing inputs and unsupported entries. A bug inside an active run stays in that work. Fresh debugging uses the existing fix shape.

For no-run document review, share one review-aware inference between read-only preview and adoption. Cap inference at the requested review, not at plan or implementation: require the actual owned inputs and proof of prerequisites, never infer that review done. Recheck the preview's inputs on adoption. Preview writes nothing, including no workspace or migrations. Cover spec, combined and mechanical plan review with no cursor.

Persist the pause and handoff in the completion receipt before publication even without a coordinator: result, artifact references, open decisions and next action. Expose the pause after publication, including recovery. Leave the next step pending before any chaining, claim, dispatch or CLI action. Advance, pickup and idle checks report a deliberate pause, not an idle fault or completed delivery. `fr run advance <id> --continue` clears it and can select another stop. Ordinary advance cannot. A terminal step stays terminal. Reject stops behind the cursor, invalid members, skipped work and shape rebinds that lose the stop. A pause is not evidence.

Keep S2 disabled-shape checks at start, adoption and rebind, same-shape supersession and already-started progress. Use protected-tip/degradation rules, never commands from cursor snapshots. Retain schema 1. In `resolve_manifest_checked_schema` resolve shipped `@1` cursors against frozen packaged version-1 definitions, not the new schema 2 default. Do not list these as new shapes. Preserve trusted schema-1 repo overrides. Refuse incompatible or ambiguous overrides with a restore or explicit rebind path. Keep ID/member drift checks. Normalize known legacy roles by A, other legacy agents to `generalist`, mechanical nodes to `engine`; mark as defaults, not observations. Preserve prior grouping.

Extend `fr run reshape` with a previewed `--yes` same-run schema transition for compatible graphs including planless debug. Compare trusted source and target; require matching completed prefix and inputs, no open attempt and no lost gate, pause or evidence. Retain history. Before debug completes allow a normal declaration on the new shape; after debug but before delivery attach the typed declaration through the transition and reopen independent review, retaining prior review only as history. No legacy undelivered fix can pass without this. Preserve the existing narrow `fr-debugging@1` delivered queue exception in D. Refuse incompatible cross-schema mutations. Use registered hops and frozen readers for changed artifact kinds and reject future stamps.

Every run-bound reader including verification defaults, PR rendering and queue corroboration uses the common version-aware lookup. Test a new default against a running @1. For completed debug on an undelivered legacy run, reshape reopens debug in declaration-only mode: preserve the fix, require a new record and the same validated debug resolve, then a fresh review even if the old review had finished. Reshape itself never writes a declaration.

Pin normalized execution digest, role and input revisions per issued attempt. Include ordered structure, continuation, staffing, coordinator, skills, command, requirements, tier, evidence and gates, not descriptions. Bind a legacy run for remaining work only. Unissued work takes revalidated trusted fields, reporting and recording changes. A changed issued contract holds that attempt: show differences, restore or abandon and reissue. Structural changes still require safe reshape or eligible supersession. Never transfer proof to changed work or synthesize historical dispatch.

### C. Unit, proof and publication

Expose a versioned `unit` object in advance and pickup and a side-effect-free JSON projection on `fr run status`. Identity: space, repo, opaque feature and run IDs, step and unit key (or lifecycle kind and exact instance), monotonic dispatch attempt. Include workflow/version, contract digest, station, staffing, coordinator/handoff, kind, named agent and tier, ordered skills, logical input references and revisions, output and evidence obligations, prerequisites, operator gate, expected cursor revision and applicable product head/code tree. Return ready action or wait reason, blocking identities and observable wake condition (operator response, explicit continue, publication, check completion, predecessor pass, merge or repair). Name unreadable inputs. No credentials, host paths or transcripts.

Keep `fr.run.units` as attempt owner. Reuse flat and phase keys; a group is not an extra ticket. Check the same decision before claim, brief and return. Compare attempt, cursor digest, inputs and contract under write locks. Retain failed and abandoned attempts. Lost sessions hold until reconciled or abandoned. No late return closes a successor. Retain transcript and reviewer gates and distinguish observed from unobservable evidence. A repeated identical completed request reads its receipt; contradictions refuse.

The issued attempt, contract and original input revisions are immutable. Compare the latest cursor to the issued revision plus the chain of validated same-attempt transitions only. Claim, evidence additions and human results name the attempt and predecessor revision; advance the expected revision under the same lock, never refresh it from arbitrary disk bytes. Changes to an input that is also an output require an owned write with matching preimage and result digest in the record or a recorded same-attempt transition. Reject any other input drift. Test child claim, review edits and tester proof during deliver against competing writes.

The engine exports data, never imports a runner. Keep `fr_dispatch.protocols.Source`, `WorkItem`, tick and tracker writes unchanged. Use `Layout`, the placement view and the landed #1953 R42 pushed-root and pin rules where applicable. Resolve the placement commit once per read, verify branch, feature, cursor and required blobs there and product code reachability separately. Local-only is not remotely runnable. No quiet discovery on product main, no empty answer for an inaccessible space. No new scanner, binding, lease, host admission, messaging requirement, model loader or cncd station. No runner becomes a step scheduler.

Extend record application, `fr.run.writes`, CLI completion and placement commits. Include only owned metadata, durable emitted artifacts, journal, proofs, handoff and cursor. Consume the transient record in the same boundary. Product edits must already be committed and match the witnessed clean tree. Never auto-stage unrelated edits. Group completion belongs to its final member. A CLI chain commits and publishes each completed step before entering the next; record an attempt before a potentially effectful command. Persist blocked and failed reasons and evidence. A commit warning is not success.

Key a boundary by ticket, attempt and transition, with a payload digest. Derive commit identity from its containing commit. Restore owned bytes on pre-commit refusal; after commit never roll back behind HEAD. Compare local receipt with fetched publication and matching code revision. On rejection or lost acknowledgement stop, show key and pending action and reconcile: matching receipt and reachable code succeed, absent receipt retries only permitted publication, conflicting content or uncertain external side effect holds for inspection. No duplicate journal append, review, CLI command or push of changed work on retry. Protect writers with the placement lock, cursor compare-and-replace and existing vetted bounded replay. A crash after opening a CLI attempt without a receipt is an uncertain effect.

- `repo`: publish every boundary on the feature branch through `fr push` under git policy. No remote means explicit local-only. Preserve `Fr-Commit: boundary` as a segment break alongside migrations and merges in `git.history: squash-unpushed`. Reconcile by key and digest, not a pre-squash SHA. Recommend quiet in workflow and placement guidance to avoid extra PR CI. No automatic placement change; the batch engine still refuses repo placement.
- `quiet`: use the guarded `fr` writer and push path. State alone moves only `fr`; publish changed product and state atomically or neither. No empty product commit. Preserve vetting, frozen-feature checks and approval policy. Resolve allowed product squash before binding the final head; never squash `fr`.
- `stealth`: every state write goes to the tracking repo. Distinguish the last pushed target from local code. Never publish product before deliver. Each target push and draft creation needs separate verified consent, including fixes. No target labels, comments or issues. On another host hold if code is absent.

A denied or `ask` publication waits. No automatic PR per step. Under #1748 off-product state pushes neither request CI nor create PR events. Preserve deferral and explicit request, without a new lane or ref. For proof-bearing units use the suite verifier and CI witness (tested SHA, applicable base and tree) or eligible fresh full local proof. Revalidate reuse and gate checks after product or base changes. Pending CI retains the attempt and exits 75. Missing outside the existing wait window, superseded, red or invalid results refuse. Fast-tier advice never counts. Stealth phases never push early for proof. Delivery verifies the actual PR and honours managed settlement. A subsequent fix invalidates stale proof.

State-only quiet pushes obey push policy too. When consent is owed bind an individual request to branch, actual destinations, product head, boundary key and content digest; use a run-owned decision even before any spec/debug journal exists. Exclude only the approval envelope from the signed-off payload. Consume once on proven publication; an uncertain result reconciles that same payload first. A second boundary at the same head needs a different decision. Tracking writes under stealth retain tracking policy and never confer target consent.

No shared quiet push may carry a different feature's unconfirmed boundary. Under the placement lock inspect the entire outgoing range, including replay, for pending receipts. Keep a consent-blocked or rejected pair pending and block all other publishers (ordinary push included) until its owner reconciles that exact boundary. Test two features sharing a placement and a rejected atomic pair.

### D. Planless work and lifecycle handoff

At cause confirmation ask about operations and human checks. Require `followup` on the new debug contract: one durable stamped run artifact via layout, supplied by the step record and bound by logical identity and digest. Not a pseudo-plan, transient record, runbook or journal prose. Review checks it with the fix. Changes invalidate dependent review and affected verification. Planned work retains the plan carrier. Reject mixed carriers, foreign ownership, path escapes, links, duplicate keys/IDs and unknown fields.

```yaml
schema_version: 1
environments: [stage, prod]
ops: []
tester:
  - {id: switch, phase: pre-merge, action: Switch both configurations, expect: Both reconnect}
  - {id: inspect, phase: post-merge, env: prod, action: Inspect the rollout, expect: All replicas ready}
```

Alternatively `schema_version: 1` with only `none: <nonblank reason>`. Otherwise require at least one typed op or tester step. Reuse the canonical op model, dependency validation, runbook restrictions, probes and trust. Tester entries require stable ID, phase, action and expected result, optional declared environment. Reuse ordered environment validation against repo settings. A pre-merge op never creates an environment-scoped gate. Refuse gate-bearing work under disabled gates, never discard obligations when policy or missing evidence prevents execution.

At debug resolve share applicable plan self-review checks, including refusal of stub checks and print-only apply commands. Reject dependencies that cannot be met in lifecycle and instance order even when acyclic. A review correction or changed fix on an unmerged schema-2 run uses the previewed reshape with `--reopen-debug` (reconcile any holder first), retaining history and reopening declaration-only work, review and delivery. Reject amendment shortcuts. Require renewed proof against the current fix and declaration.

`fr ops stub --run <id>` is a preview-only checklist. During debug use the one owned debug journal from the in-progress record's `emitted.debug` or committed emission. List the unique confirmed `root-cause` and fixed `finding` IDs and titles in journal order, then prompt for phase, environment, operation, check, dependencies and tester alternative per fix. Report missing cause or fix. Do not parse prose as commands, infer none or emit runnable YAML from titles. Refuse `--plan` and `--yes` with `--run`; only validated debug resolve creates the artifact. Preserve plan preview and write.

One typed source reader for plan/spec or debug follow-up at a pinned revision returns validated obligations, explicit absence or named error. Use for `run_exit`, PR rendering, pickup, queue, walkers, gap checks, evidence and close-out. Fold all matching cursors. Missing, mismatched, unreadable or ambiguous inputs hold admission and completion; unknown ops conservatively hold both sides. A declaration is evidence input, not executable trust.

For planless operations carry the run and pinned source digest through trust, status, apply, attest and prove (`--run` instead of `--plan`, check the pin on every call). Scope grants outside the checkout to the source and op. Reuse typed evidence entries in the owned debug journal before merge and its `after-merge` ledger afterward, registering the layout and journal changes; read both in order, never mutate frozen inputs. Pin exclusions cover only verified evidence writes, not declaration edits. Exercise actual pre and post operations through these paths.

Current main already corroborates one delivered legacy debug run in `fr.triage.cursor` and grants its narrow no-plan exception only at `batch_pr` attribution. Preserve that exception for already-delivered `@1` via the frozen shape and existing facts-25 proof: a matching trusted debug dispatch, sole completed run, owned readable journal, no competing plan, feature or override, exact pushed head, branch and PR. Never treat a legacy omission as a declaration or use it to release an explicit hold. For schema 2 validate the owned declaration, applicable delivery and reviewed proof at the pinned revision before crediting no pre op. Retain independent intent at attribution: a goal masquerading as debug never clears a hold. No changes to #2083 relationship data or scheduling.

The cutover is the scope's first collection under the new attribution contract. Freeze the fetched placement tip for each repository there in durable state, under the existing writer lease. Grandfather only tuples (repository, branch, PR, run, product head) proven delivered at that immutable tip and still corroborated now. No fallback to a later tip, cursor clock or older client claim. Missing cutover evidence holds. Test identical current proof with different delivery states at cutover.

`fr tester gate --run <id> --phase pre-merge` runs on the host in the active fix workspace during delivery before requiring an emitted PR. Verify run, branch and committed clean tree. With `--yes` at the human's terminal append outcomes to a versioned run-owned `tester-results` artifact beside the declaration via layout and placement writer. Record run, step, actor, time, outcome, evidence, tree and declaration digest. Only the walker writes, with independent human confirmation and a protected host receipt of the result digest outside the checkout. Another host must reconfirm without that receipt. Retain history and use the latest matching result per step. Only verified success or reasoned authorized not-applicable satisfies a step.

Derive `tester-pre` at debug deliver from the pinned declaration, outcomes and receipts. Refuse caller-supplied proof. Record result digest or verified absence. Owed, failed, stale, unreadable or absent required results hold deliver. A changed fix must renew this check before the new head counts as delivered. No post-merge tester label for pre work alone. Post work uses the merged walker. Pure previews of both gates need no terminal and create no workspace, trust, pin, state, probe or forge write. Mutating flags, including reset, pin and order exceptions, retain terminal, confirmation and access guards. Explain in adoption help that ordinary adoption writes immediately and supersession previews without `--yes`.

Render pre/post verification owed, manual operations and no-follow-up reason from this source in the full record and where PR settings allow. Keep minimal bodies private. Extend both lists in `fr.ops.prose` with `after merging`, `after the merge` and `once merged`, retaining prior phrases, case folding and exemptions. Check specs with the existing command guard and live PR bodies with `handwritten_after_merge` for both flows, not investigative journals. Refuse handwritten PR steps under After merge, Post-merge steps, Rollout and all three new forms; name the applicable carrier.

Schema 2 `continuation: delivery` selects the shared declarative handoff for all three shipped workflows. Require it for workflows emitting a delivery PR. Fix roles, prerequisites and owners by kind, never arbitrary shell or redefined pass rules. Delivery remains the last cursor step and driver readiness fact, not a merge, pass or archive. Project later units from the owners' records without editing a merged cursor. Follow the landed gates-and-queue R29a–h and R36a–b:

- Pre-merge operations create one `ops-pre` unit (station `ops`), not a spec gate or environment instance. Hand off to the existing pre unit. Admission uses live head, trusted marker and writer label, checks, operator confirmation and clean succession. Label removal cannot erase work. A changed diff voids the pass. Pre-only work owes no post op. Waiting for merge releases the worker; only the existing queue or authorized external merger lands work.
- Require verified landing before each distinct `ops-post` or `ops-post@env` (`ops`) and `tester` or `tester@env` (`tester`). Recheck trust, profile, pinned artifacts and merge facts without depending on the pre host. No environment means unscoped, never wildcard. Retain fail-closed stage-one fold and ambiguity checks. Check ops live on the current default tip. Honour earlier landings at the same environment and the unscoped barrier. An order exception closes no earlier work.
- Key evidence by run, landing, kind, environment and obligation. Never accept a sibling, prior revision, local progress file or unrelated label. Use the owning `after-merge` ledger off product; a ledger entry alone is not a trusted forge pass. Missing trust holds, including where stealth forbids a required action. Repo retains its archive path.
- Derive expected instances from the pinned source plus applicable holds, not remaining labels. A normal batch `after` requires landing and every required ops-post pass, even for environments not holding a final. Preserve the obsolete exception. Tester alone is not an ops dependency. Epic needs still respect actual issue closure. Close-out waits for all post passes and owed outcomes. Hand off once to the existing idempotent close-out owner. Waits and mechanical close-out use `engine`. The train never waits for a post unit to finish landing. Only the release owner interprets `holds_final` and the gated window. No parallel queue, lease, release rule, label dialect or legacy gate writer.

For schema 2 bind the authoritative pre marker and settled release to run and reviewed obligations digest as well as head and patch-id. A same-head declaration change voids the pass. Extend the existing trusted post marker and deduplication key with run, landing, instance and obligations digest. Read qualified passes per matching run; only their complete join earns PR-level passage. Removed labels do not erase obligations; unqualified historical passes cannot credit new obligations. Test two matching runs both owing `tester@prod`, one pass, both passes, and removal of the shared label.

Require verified writer authority on the marker as well as the label, and the same pinned obligation set and complete join in triage release facts and the independent release checker (`scripts/release_forge.py`). Both must read the extended pre grammar; inaccessible or disabled required comments hold. Test both against partial and complete sets. Direct `fr gate pass` and retries use the same source, order and scoped proof; no unbound tester, `--walks owed` exemption or shared passed label can discharge typed obligations. Preserve old row-only behavior only for a proven legacy case.

## Design shape

```text
manifest + cursor + pinned inputs → next unit or named wait
  solo driver → skill work / named child / engine action → checked record
  committed boundary → policy publication → requested stop or next unit
  debug + followup → independent review → deliver (pre tester proof if owed)
  delivered → ops-pre if owed → existing merge decision → verified landing
    ops-post[instance] → all required ops-post passes → dependency satisfied
    tester[instance]  ┐
    ops-post[instance]┴→ all post passes + outcomes → existing close-out
```

## Verification

strategy: candidate
- solo-live-handoff: client-live — before merge run `tests/scenarios/solo-live-handoff.sh` separately on disposable Claude Code, OpenCode, Hermes and omp clients with the operator. Exercise standalone work and a justified coordinator. Observe same-workspace child dispatch, independent review, intentional stop, new-session pickup and no repeated work. Record each result separately; fixture setup alone never proves a walk.

Candidate scenarios cover shipped and overridden manifests, compatibility and field drift, standalone selectors, duplicate and late returns, lost acknowledgements and uncertain effects, concurrent writers, consent, both history policies, stale CI and local proof, typed planless work, forged or stale human outcomes, pure previews, removed labels, mixed runs, ordered and unscoped gates, separate dependency, final and close-out joins. Use disposable remotes and fixture facts only. CI provides suite evidence; bounded local checks are advisory.

## Test Plan

Nothing to walk after merge. The live client walks are owed before merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-workflow-solo--workflow-solo | `derio-net/super-fr` | `2026-12-batch-workflow-solo--workflow-solo` | — |
