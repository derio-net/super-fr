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
