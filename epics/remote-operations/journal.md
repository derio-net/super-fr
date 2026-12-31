<!-- fr:journal-schema=8 -->
# Journal: remote-operations

<!-- fr:journal kind=discovery scope=epic id=epic-input created=2026-12-29T08:09:58+00:00 input=true -->
### epic-input · discovery · Operator input and exploration from fr-operations

Operator input, selected excerpts from the fr-operations exploration:

“C. But we would need a full RBAC here.”
“I like the direction but this is getting quite ambitious. We should split it accordingly so we get the updated (local) view sooner. Isn't this a fr-wayfinding candidate?”
“B. Let's continue.” [Replicated operational summaries.]
“C. Let's continue.” [Risk-based remote commands.]

Informal exploration while the Q8 journal write is blocked, not a verified journal decision.

B — Replicated operational summaries. The remote service retains a compact representation of current operations and significant historical transitions. Detailed information is requested from the originating host on demand. A disconnected host shows its last observation as stale. Detailed logs and transcripts stay local by default; credentials and environment variables are never replicated.

**Would you prefer A or B?** The practical question is whether you want to be able to check the latest known state of your operations from your phone even when the originating host is offline.

Operator answer:
B. Let's continue.

Informal exploration while the Q8 journal write is blocked, not a verified journal decision.

**C — Hybrid by risk.** Low-risk requests such as investigations can wait in a mailbox. Consequential actions such as merges, approvals, releases and destructive recovery require a live connection and fresh confirmation.

There's also a useful distinction here: you could queue an **instruction** to prepare the next wave without queuing the **authorisation** to start it.

Which model would you prefer?

Operator answer:
C. Let's continue.

Exploration for operational-observability and remote-operations, not verified journal decision evidence.

What should it collect by default?

- **A — All fr-managed activity.** Automatically observe every fr workflow on the host. Repository and scope permissions determine who can subsequently access it.
- **B — Explicitly enabled repositories.** Observation is opt-in per repository. Nothing is collected until enabled.
- **C — Tiered collection.** Automatically observe basic operational metadata for fr-managed activity locally. Detailed activity requires repository-level permission. Remote replication requires separate explicit authorisation.

I'd recommend **C**, with a strict distinction between collection and disclosure. Even locally, an Orchestrator responsible for one organisation shouldn't automatically gain access to another organisation's activity just because both use the same host.

This would also allow sensitive repositories to disable detailed observation entirely without losing basic health reporting.

Operator answer:
Agreed, C. Let's continue.

Informal exploration while the Q8 journal write is blocked, not a verified journal decision.

**Would you want these authority profiles as a first-class fr concept, or should we leave authority entirely to the existing Stations and repository policy mechanisms, extending those where necessary?**

I'd lean towards the latter, with named profiles as convenient presets over the same underlying permissions rather than a second authorisation system.

Operator answer:
Agreed, the latter. Let's continue.
