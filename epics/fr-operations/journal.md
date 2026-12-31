<!-- fr:journal-schema=8 -->
# Journal: fr-operations

<!-- fr:journal kind=discovery scope=epic id=epic-input created=2026-12-27T18:17:51+00:00 input=true -->
### epic-input · discovery · Epic input

Operator messages in order. Bracketed annotations supply discussion context, not recorded decisions. Screenshots and private attachment paths omitted.

Discuss a more detailed wave operations view with me. Discussion only: no implementation, issue filing, changes to the running driver, or formal spec yet. My question was: can I visualise the whole process, where each issue is, whether it is being worked on in a session, running CI on the forge, waiting in a queue, etc.? We already have the fr triage Batches Kanban, wait badges, queue, dwell times, activity and History replay. Explore extending these instead of building another dashboard. Consider how I could follow one issue through a batch, see active phases/subagents, PR and queue CI jobs and blockers, and tell what needs my attention or is stale. Use the existing board and docs as context, distinguish what is already visible from what would need new data, and start with a concrete idea and a focused question for me. Stay interactive; do not take over wave 38.

[C referred to switching between Kanban and Operations on Batches.]
C. Can you show me what the operations view would look like for a whole wave?

Btw, together with this work we will also touch the UX in all the triage pages, it annoys me that Batches and History are wide but the other ones are a center-column, that the Backlog/Issues/.. tabs are not in the same place across the pages and that the pages are very noisy. All sections should be toggleable (like "Since last report", "Needs you now" etc), the Issues filters must be fixed (currently selecting "in-flight" and "untouched" gives 0 results, it's an AND, I would expect an OR here). I would like to easily see e.g. all issues that are NOT done, then the number of issues shown in the "Backlog by tier" could be "147 (33)" i.e. "[all (filtered)]". The Ranked Features list is not very useful, I don't understand how they are ranked, are they up-to-date, if so, why are the ones that are done (State: 0 open) still visible? They should e.g. be filtered by completion stage. The ones that are parked, why are they parked? Also, the search/filter controls is under "Backlog by tier" but also affects "Awaiting Live" and "PRs". 
Batches: There is a lot of noise there that should be presented better [Batches screenshot]
Origins seems to e dead, is it still being updated or was it a one-off?
Architecture has a huge "Other" column, I think we can do a better and maybe more dynamic split here. This, too, seems dead. The section with the Wave Driver mentions "fr 5.5.0 (now)".
History is also very "messy": [two History screenshots]

[The latter referred to a landing page combining attention items, active wave summary and next up.]
The latter. Can you show me what that would look like?

[A referred to naming the landing page Overview.]
A.
another thing I've been thinking, currently the driver runs every two minutes if I'm not mistaken. How would an event-bus-based flow look like?

[C referred to local by default with an optional service for distributed operation and remote monitoring.]
C. How would the webhook relay work?

[B referred to a self-hostable component.]
B. How much would it cost to run this on Cloudflare?

[Yes referred to remote access to the six triage pages.]
Yes. How would authentication work?

[C referred to full operational control, including waves, batches, sessions and hosts.]
C. But we would need a full RBAC here.
I like the direction but this is getting quite ambitious. We should split it accordingly so we get the updated (local) view sooner. Isn't this a fr-wayfinding candidate?

I think that we should decide how we cut the work once we've "found our way". Or is it that fr-wayfinding can only ever produce a single epic?

[One exploration, without predetermining the number of epics or children.]
Agreed. Let's start fr-wayfinding.

<!-- fr:journal kind=discovery scope=epic id=operations-exploration created=2026-12-27T18:18:55+00:00 -->
### operations-exploration · discovery · Monitoring, role boundaries and release safety: informal exploration

Informal discovery before chart questions, not a verified decision.

Operator: I keep switching between the sessions, GitHub Actions tab, the driver logging terminal and the Orchestrator to see what they're doing and whether they're actually working or stuck.

[The discussion covered three levels of session visibility: health and phase, concrete work and subagent activity, then a read-only view of the visible session conversation.]
Operator: All three, with progressive disclosure.

Informal exploration before chart questions, not a verified decision.

Operator: hmm, I was just thinking, won't progressive disclosure massively increase the data flowing through the cloudflare deployments, making a free version unlikely? If it's so, I think we need to scale back, at least for now and revisit later.
To your question: I ask the Orchestrator mostly.

Question: When you ask the orchestrator to investigate something, would you prefer to continue initiating that yourself, or would you like the system to do it proactively?

A — Manual. Flag suspected stalls and let you decide when to ask.
B — Automatic investigation. Ask the orchestrator to investigate suspected stalls and report its findings, without taking corrective action.
C — Automatic investigation and bounded recovery. Let the orchestrator resolve certain predefined problems autonomously, escalating the rest.

Operator: B for now, C later.

Informal exploration before chart questions, not a verified decision.

[B referred to a separate, higher-level agent overseeing the entire wave, the driver and all the batch sessions, not an individual batch's fr-goal orchestrator.]
Operator: B. This will become an independent Station down the road (not sure whether it's called Orchestrator there, too, but now it's adhoc)

Informal exploration before chart questions, not a verified decision.

[The first option was responsibility for an entire wave and continuous monitoring.]
Operator: the first. The Orchestrator is responsible for triage, starting and stopping the waves and even merging, if authorised.

Informal exploration before chart questions, not a verified decision.

Question: How do you currently authorise the Orchestrator to merge?
[A was blanket authorisation for the duration of a wave.]
Operator: A. Conversationally for now.

Informal exploration before chart questions, not a verified decision.

[The latter referred to “handle everything within your authority and only come back when you genuinely cannot proceed”.]
Operator: The latter. And let me know when the wave is complete.

Informal exploration before chart questions, not a verified decision.

[Option C was notification when all code has landed with any outstanding obligations, and another when fully closed out, with one notification if the two milestones coincide.]
Operator: C. But the continuous queue can start the next wave even though previous still have work pending. The future Stations should take over after merge (DevOps and Tester Stations)

Informal exploration before chart questions, not a verified decision.

[C referred to delegated post-merge responsibility with oversight. Specialist Stations own execution and routine investigation. The Orchestrator receives exceptions, overdue work and failed handoffs, intervening before escalating to the operator.]
Operator: C. But these have to be congruent with the Stations epic

Informal exploration before chart questions, not a verified decision.

Operator: there are two levels here and I'm not sure I'm using the correct term. Across issues, we need an Orchestrator to be responsible for the waves & driver. And inside an issue, we need another agent (both in Solo and in Stations mode) that pushes the issue along. Now that is just an adhoc role, the agent that happens to be active when `/fr-goal` or `/fr-debugging` etc are invoked. In Solo it works fine right now, as fr drives the workflow, but in Stations mode it needs to be a Station, too, I think? I don't remember exactly.

Regarding the Product Owner, yes, I think the Orchestrator should defer to her for prioritisation & wave composition. But that has not been decided yet I think (can you check?)

Informal exploration before chart questions, not a verified decision.

[C was continuous planning: the Product Owner maintains backlog priorities and constraints; the Orchestrator assembles eligible work and consults her on trade-offs.]
Operator: posed like that, I would say C. But then do we even need waves anymore? Also, the Product Owner was mentioned alongside with (fr-)brainstorming before. There is also (fr-)wayfinding that someone needs to do. But that is yet another responsibility. And fr-a-la-carte means that any number of workflows are coming. Will we need more Stations in the future? Possibly and maybe it makes sense to do that, but still, we should be careful to not overengineer.

Informal exploration before chart questions, not a verified decision.

[The former meant continuously working through a prioritised backlog without needing the operator to start the next wave.]
Operator: The former, but I would like to be able to set limits. And there is the issue of versions. I've been bitten in the past by the release of buggy versions that tool a lot of time to fix. We currently have the RC and stable versions scheme which would conflict with consecutive waves, as they would prevent a stable release indefinitely if not done deliberately.

<!-- fr:journal kind=decision scope=epic id=stable-admission created=2026-12-27T18:23:00+00:00 decided_by=operator -->
### stable-admission · decision · Q1: Keep fixes and non-blocking changes moving during stabilisation

Keep development continuous, but give each RC a chance to become stable. The current queue separates waves while gates are open. Once the last gate clears, another gated PR can enter before the stable tag. A ready PR normally takes priority over an automatic release-only train. That can mean another RC instead of a final.

In all three options, work and PR checks can continue within your limits. A failed or unreadable required gate still blocks stable. A deadline triggers investigation, never a waiver.

Q1. While preparing an RC for stable release, which new changes may land before the stable tag is confirmed?
A — Only fixes for this candidate. Recheck the affected evidence after each fix. Most predictable release contents; unrelated merges wait.
B — Fixes and changes that add no new stable-blocking gates. More throughput, but the code being verified can still move.
C — Keep merging on main, but stabilise a separate, pinned release line. More parallelism, with extra CI, fix propagation and release machinery.

Operator answer:
{"release":"B"}

<!-- fr:journal kind=decision scope=epic id=wave-release-goal created=2026-12-27T23:29:27+00:00 decided_by=operator -->
### wave-release-goal · decision · Q2: Target a stable release per wave; defer queue admission, not builds

Q2 — When should stabilisation begin?

- **A — Immediately after the first RC.** Smallest release scope, but potentially frequent interruptions to gated merges.
- **B — After configurable limits.** For example, 24 hours since the first RC, five RCs, or ten changes since stable, whichever comes first.
- **C — Scheduled release windows.** For example, enter stabilisation every Tuesday and Friday.
- **D — Orchestrator discretion within hard limits.** The Orchestrator can initiate stabilisation earlier based on risk, accumulated changes or operational circumstances, but cannot postpone it beyond configured limits.

In every case, reaching a limit **initiates stabilisation, never forces a stable release**. Required verification must still pass.

Operator answer:
The goal should be a Release for each Wave. So, as the Wave's issues get merged and slots free up, the wave driver/orchestrator should ban batches from following Waves that introduce blocking changes

By the way, the "continuous development, with deliberate stabilisation periods" is the current operating mode for the wave driver.

Operator clarification:
"Subsequent waves must not introduce blockers": They may, and they may be built, but their PRs are just not queued until the previous Wave clears and a release is cut.

<!-- fr:journal kind=discovery scope=epic id=local-views-exploration created=2026-12-27T23:30:17+00:00 -->
### local-views-exploration · discovery · Operating limits, cross-repository waves, Operations, Timeline, filters and Roadmap

Informal exploration before chart questions, not a verified decision.

[The discussion covered concurrency, resource consumption, financial limits, unmerged work, lookahead, scope and unattended execution time.]
Operator: All of the above, but I think most of these should be configurable per repo. For example, for super-fr, I don't care about stopping unattended execution at some time nor the financial aspect. But a wave that runs in a certain host has to fit. There is already either an issue or an implementation about this, and a new repo about secure unattended development that allows deploying agents in remote hosts ([private related repository])

Informal exploration before chart questions, not a verified decision.

Operator: currently we can create a triage per repo, per org or per set or repos (verify this). An Orchestrator can then take the results and run waves on any of those levels

[The former meant a repository that has published its stable release can admit release-blocking changes from the next wave while another repository in the scope is still stabilising.]
Operator: The former, unless there is an explicit dependency between the repos.

Informal exploration before chart questions, not a verified journal decision.

Would you prefer to rename Batches to Operations, or retain Batches as the familiar entry point and introduce Operations as a view within it?

Operator: The former. Let's rename Batches to Operations.

Informal exploration before chart questions, not a verified journal decision.

Should Flow become the default view, replacing Kanban as the landing experience? I'd also remember your last selected view per scope.

Operator: Yes. Can you show me what Flow would look like?

Informal exploration before chart questions, not a verified journal decision.

[The hybrid combines compact batch rows, workflow progress strips, separate PR and queue CI status, and a contextual inspector. Follow would pin a batch or issue as it moves through delivery.]
Operator: I like the hybrid. Follow sounds nice, as well. Can you show me what the right-hand drawer would look like?

Exploration before chart questions, not a verified journal decision.

[The proposal was to use the hybrid Flow view, a non-modal resizable persistent inspector shared by Issues, Operations and History, contextual Summary, Session, CI, Timeline and Artifacts tabs, a full-width option, keyboard navigation, deep links, stable refreshes and a full-screen small-screen inspector with Back. Follow persists independently of the drawer and notifications.]

What do you think? Should we adopt the drawer as the primary detail mechanism throughout the triage pages, keeping inline expansion for sections and groups only?

Operator: Yes, let's go with the drawer. I agree with your recommendations

Informal exploration before chart questions, not a verified journal decision.

[The proposal made the execution timeline History's default, with Replay available from a selected point in time and preserving scope, wave, batch and timestamp. The alternative placed the historical board underneath the timeline.]
Operator: Timeline primary, Replay complementary. Nice work 🙂

Informal exploration before chart questions, not a verified journal decision.

[The latter was the compact Issues toolbar with saved views, search, Add filter, editable filter chips, OR within a dimension, AND across dimensions and display options.]
Operator: The latter. Let's see the Features view.

Informal exploration before chart questions, not a verified journal decision.

[Asked whether to call the feature and epic view Features or Roadmap, and whether Roadmap should be top-level rather than under Issues.]
Operator: Roadmap, and yes, let's make it a top-level entry.

<!-- fr:journal kind=decision scope=epic id=unified-roadmap created=2026-12-27T23:34:01+00:00 decided_by=operator -->
### unified-roadmap · decision · Q3: Rank initiatives from exploration through delivery on one Roadmap

Q3
## What belongs on the Roadmap?

There's an interesting consequence of this change. We're currently conducting wayfinding for Operations, but it doesn't yet have a published epic or implementation issues. Today's ranked features wouldn't naturally capture that.

Should Roadmap include work at this stage?

- **A — Published work only.** Keep it strictly grounded in tracked issues and epics.
- **B — Include exploration separately.** A collapsible *Under consideration* section for unpublished wayfinding charts, without assigning them delivery priority.
- **C — One prioritised roadmap.** Allow initiatives to be ranked before decomposition, with explicit lifecycle stages from exploration through delivery.

B keeps the distinction between exploration and commitment clean. C gives the future Product Owner a more comprehensive strategic planning surface, but requires prioritising work whose scope may still be unknown.

Operator answer:
C. Let's see what that would look like.

<!-- fr:journal kind=decision scope=epic id=automatic-roadmap-discovery created=2026-12-27T23:41:17+00:00 decided_by=operator -->
### automatic-roadmap-discovery · decision · Q4: Show new wayfinding charts automatically as unranked initiatives

## Q4 — When should an initiative first appear?

- **A — Automatically.** Creating a wayfinding chart makes it visible on the local Roadmap as an unranked initiative. The Product Owner can prioritise it later. Nothing gets forgotten, but exploratory work may accumulate.
- **B — Deliberately.** A wayfinding chart remains outside the Roadmap until the operator or Product Owner explicitly adds it. A cleaner portfolio, but potentially less visibility into ongoing exploration.

Neither option publishes an issue, commits to delivery or authorises execution.

Operator answer:
A. Let's see the Dependencies view.

<!-- fr:journal kind=decision scope=epic id=proposed-dependencies created=2026-12-27T23:51:14+00:00 decided_by=operator -->
### proposed-dependencies · decision · Q5: Surface suggested dependencies separately from confirmed prerequisites

## Q5 — Should dependencies be discovered proactively?

- **A — Declared only.** Display relationships explicitly recorded in charts, issues and other authoritative sources. Predictable, but missing dependencies remain invisible.
- **B — Declared and suggested.** Allow the Product Owner, Architect or Orchestrator to identify possible relationships during their regular work. Show these separately, with reasoning and provenance, until confirmed.

I'd keep suggested relationships visually distinct and independently toggleable. Regardless of the choice, only confirmed, applicable prerequisites should influence execution.

Operator answer:
B. Let's see the Lifecycle view.

<!-- fr:journal kind=decision scope=epic id=lifecycle-workstreams created=2026-12-27T23:56:33+00:00 decided_by=operator -->
### lifecycle-workstreams · decision · Q6: Show one card per initiative with optional Expand workstreams

### Q6 — How should Lifecycle represent mixed-stage initiatives?

**A — One initiative, one card.** Place it in its principal delivery stage, with a breakdown of the other stages inside the card. The portfolio remains compact, but some parallel exploration is less visible.

**B — One card per independently progressing workstream.** The same initiative can appear across several columns, with each card identifying its parent. More informative, but potentially much noisier.

We could also support **A as the default with an optional Expand workstreams display setting**, effectively giving you both perspectives without duplicating the underlying data.

Operator answer:
A with the optional Expand workstreams. Let's see what that would look like.

How many questions do we have? It seems that we are still at the UX stage

<!-- fr:journal kind=decision scope=epic id=optional-live-reader created=2026-12-28T00:24:19+00:00 decided_by=operator -->
### optional-live-reader · decision · Q7: Keep generated reports and add an independent read-only local live reader

## Q7 — How should local observation work?

Today, fr generates HTML reports. The Batches page periodically reloads itself, but it can only show what was known when the page was last generated.

That becomes a limitation when you want to inspect a session's current activity, individual CI jobs or an agent's latest progress.

I see three architectural options.

### A — Enhanced static reports

Keep the existing model, collecting more information when generating the pages.

- No additional processes or services.
- Reports remain portable and usable offline.
- Freshness depends on collection frequency.
- Detailed session activity increases report size and collection cost.

### B — Local application server

Run a local service that provides the UI and queries operational sources on demand.

- Live updates without page reloads.
- Detailed information retrieved only when requested.
- Requires a running service, lifecycle management and local access controls.

### C — Hybrid: static reports with an optional live reader

```mermaid
flowchart BT
    S[Sessions] --> O
    F[Forge] --> O
    D[Driver] --> O
    R[fr records] --> O
    O[Shared observation layer]
    O --> P[Generated reports]
    O --> L[Optional local live reader]
    P --> UI
    L --> UI
    O -.-> E[Future event bus]
```

The same UI works in two modes:

| Capability | Offline | Live |
|---|---|---|
| All triage pages | Yes | Yes |
| Flow and Kanban | Last observation | Continuous updates |
| History and Replay | Recorded history | Updated history |
| Session activity | Last observed state | Current activity |
| CI jobs | Recorded results | On demand |
| Detailed logs and transcripts | Not embedded | Local, on demand |
| Driver required | No | No |

If the live reader disappears, the UI falls back to its last known state and explicitly indicates that it is no longer live.

The reader would be independent of the driver, **read-only by design**, and could also observe manually initiated `/fr-goal` and `/fr-debugging` sessions outside waves.

I'd recommend **C**. It preserves the simplicity of today's installation while providing a natural foundation for remote observation later. It also avoids making a functioning driver a prerequisite for diagnosing a broken driver.

Which would you prefer?

Operator answer:
C. How would the live reader be started?

<!-- fr:journal kind=decision scope=epic id=host-reader-lifecycle created=2026-12-29T08:07:15+00:00 decided_by=operator -->
### host-reader-lifecycle · decision · Q8: Default to on-demand reading with per-host offline and persistent modes

## Q8 — What should the default be?

- **A — Automatic on demand.** `fr triage open` starts or reuses the reader. `--offline` explicitly opens the static report instead.
- **B — Explicit opt-in.** `fr triage open` opens static reports unless `--live` is supplied.
- **C — Configurable per host.** Default to automatic on demand, but allow a host to prefer offline or persistent operation. Your workstation could use automatic mode while a dedicated supervision host runs persistently.

I'd go with **C**, particularly given your plans for distributed execution and unattended hosts.

Operator answer:
C. Let's continue.

<!-- fr:journal kind=discovery scope=epic id=delivery-boundaries created=2026-12-29T08:07:57+00:00 -->
### delivery-boundaries · discovery · Three delivery charts, shared authority and orchestration handoff

Informal exploration while the Q8 journal write is blocked, not a verified journal decision.

**Does this four-epic split feel right to you?** In particular, I'm interested in whether you consider Epic 3 sufficiently distinct to warrant its own epic, or whether it belongs entirely within the existing Stations and Orchestrator work.

[The proposed Epic 3 was continuous delivery orchestration, including wave policy, stable release boundaries, proactive supervision and post-merge handoffs.]
Operator: I think Epic 3 should be part of the existing Stations and Orchestrator work.

Informal exploration while the Q8 journal write is blocked, not a verified journal decision.

I'd use `fr-operations` as the originating design record, then establish three independently deliverable charts. We don't need another layer of hierarchy above them.

1. **Fully chart Triage experience now**, down to independently deliverable children.
2. Establish the architectural boundaries and initial charts for Observability and Remote operations.
3. Reconcile orchestration decisions with the existing Stations and Orchestrator work.

**Shall we proceed with that approach and start decomposing Triage experience?**

Operator answer:
Agreed. Let's continue.

Informal exploration before chart questions, not a verified journal decision. Retain the earlier triage-experience input unchanged as the original proposal.

I'd consider splitting it further:

- **S1 — Application shell:** consistent navigation, layout, typography, collapsible sections, persistent preferences and Overview.
- **S2 — Shared interaction components:** inspector, compact filters, saved views, keyboard navigation and deep links.

That would give us 12 features instead of 11, but improve parallelism and reduce the risk of a large foundational PR.

**Would you prefer the 12-feature split?** I'd lean towards it.

Operator answer:
Agreed, let's go with the 12-feature split. Let's continue.

Informal exploration while the Q8 journal write is blocked, not a verified journal decision.

**Would you want these authority profiles as a first-class fr concept, or should we leave authority entirely to the existing Stations and repository policy mechanisms, extending those where necessary?**

I'd lean towards the latter, with named profiles as convenient presets over the same underlying permissions rather than a second authorisation system.

Operator answer:
Agreed, the latter. Let's continue.

Reconciliation for fr-operations; no changes to existing issues or charts. The operator said: “I think Epic 3 should be part of the existing Stations and Orchestrator work.”

Existing commitments: event-driven-a-la-carte S4 (#1656) already covers staffing and host capacity, with the Router allocating one ticket to a station session and its named child. The Router never grants approval. The #1652 chart explicitly stops at S4; #1730 is related work built on the Router, not a fifth row to append there. #1730 already owns supervision, evidence-based recovery, escalation and learning. Its 17 Dec update defers landing to the existing owner; its 26 Dec update distinguishes permission to merge when asked from proof of approval. #1731 is completed prior art for observed waits, provenance and dwell time, not an open tracking issue. Keep #1798's approval boundary.

Proposed handoff for review, not claims about existing scope: Product Owner priorities feed wave composition; the Orchestrator supervises the driver and exceptions across runs; the workflow cursor, step agent and Router handle normal run progression. No new resident coordinator per run. Use the existing host capacity ledger, policy and shared lease. The authorised Orchestrator investigates suspected stalls, reports unresolved decisions and notifies the operator separately when code lands and when obligations close. Preserve Tester and DevOps handoffs subject to gate and staffing authority. No dashboard state or relayed message confers permission.

Keep release policy with the existing driver and queue owner, not the Router or a new epic. Carry forward fr-operations D1 and D2 explicitly: a stable target per wave, candidate fixes and non-blocking progress allowed, later work can build but new stable blockers wait outside the queue until stable publication. Unreadable or failing gates are not waivable by timeout. Independent repositories may progress independently absent an explicit cross-repository dependency. Validate the existing rule before extending it: waiting for gates is not the same as confirming stable publication. These are additions to reconcile, not assumptions that #1656 or #1730 already implements them.

Exploration for operational-observability and remote-operations, not verified journal decision evidence.

What should it collect by default?

- **A — All fr-managed activity.** Automatically observe every fr workflow on the host. Repository and scope permissions determine who can subsequently access it.
- **B — Explicitly enabled repositories.** Observation is opt-in per repository. Nothing is collected until enabled.
- **C — Tiered collection.** Automatically observe basic operational metadata for fr-managed activity locally. Detailed activity requires repository-level permission. Remote replication requires separate explicit authorisation.

I'd recommend **C**, with a strict distinction between collection and disclosure. Even locally, an Orchestrator responsible for one organisation shouldn't automatically gain access to another organisation's activity just because both use the same host.

This would also allow sensitive repositories to disable detailed observation entirely without losing basic health reporting.

Operator answer:
Agreed, C. Let's continue.

Private synthesis for review alongside the three chart inputs. Not a new operator decision. The tiered collection answer qualifies the earlier shared-summary direction: retaining a summary does not authorise its disclosure. Reuse normal placement and scope rules for existing published workflow records; do not make a local observer a new publisher. No new automatic export of observations into shared triage state.

Triage experience: the local Roadmap can discover saved wayfinding charts without publishing issues. Show those charts only to a reader with access to the source. When a report is shareable, restrict at generation, not merely by hiding UI. Include neither raw session detail nor private work from another scope. Missing or unavailable evidence must not imply a successful gate, inaction or completion.

Operational observability: fr observe is independent of triage. The default local observation of fr-managed work supports basic health. Repository permission is needed before capturing detailed activity. The producer's ability to read a source is distinct from a consumer's right to query it. A host-wide service must not widen visibility across repositories, users or organisations. Apply scope before constructing counts, dependency links, search results and histories. Being a source of activity does not make a session a Router admission, recovery target or grant of authority.

Remote operations: require a separate explicit replication grant, even for sanitised summaries, then authorise each reader and action for the relevant scope. Start with only last-known summaries and significant permitted transitions. Keep sensitive details out of replicated history. A disconnected host shows the last observed time. Queued investigation cannot acquire authority to approve or execute a consequential change.

Existing owners: preserve the Router and workflow authority split, the operator approval boundary, and the per-repository release constraints. Ordinary repository workflow publication is distinct from optional new observation replication. Investigations and escalation consume the same permitted evidence; neither replaces the existing queue or gate owner.
