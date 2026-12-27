<!-- fr:journal-schema=6 -->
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
