<!-- fr:journal-schema=8 -->
# Journal: operational-observability

<!-- fr:journal kind=discovery scope=epic id=epic-input created=2026-12-29T08:09:47+00:00 input=true -->
### epic-input · discovery · Operator input and exploration from fr-operations

Operator input, selected excerpts from the fr-operations exploration:

“I keep switching between the sessions, GitHub Actions tab, the driver logging terminal and the Orchestrator to see what they're doing and whether they're actually working or stuck.”
“All three, with progressive disclosure.”
“C. How would the live reader be started?”
“Agreed, B for now, C later. Let's continue.” [Context-specific stall thresholds first; historical baselines later.]
“Agreed, A for now, B later. Let's continue.” [Host-local detail first; shared structured history later.]

Exploration for operational-observability, not verified journal decision evidence.

Should the proposed observation interface be a **general-purpose fr capability**, independent of triage?

- **A — Triage-specific.** Everything lives under `fr triage`, and observation is primarily concerned with waves and batches.
- **B — General-purpose.** `fr observe` understands runs, sessions, workflows, hosts, issues and waves. Triage is one consumer alongside the Orchestrator, Stations and other tools.

I'd strongly recommend **B**. It means a developer running a single `/fr-debugging` session benefits from the same observation infrastructure without ever using triage or waves.

Operator answer:
Agreed, B. Let's continue.

Informal exploration while the Q8 journal write is blocked, not a verified journal decision.

[Distinguish presence, activity, progress and outcome. A suspected stall should prompt investigation, not automatic intervention. B uses context-aware thresholds configurable per repository for workflow steps, tests, CI, queue waits and human gates. C adds historical baselines once there are trustworthy observations.]

I'd favour **B initially, evolving towards C as we accumulate trustworthy historical data**.

Does that match how you'd want the system to identify potentially stuck work?

Operator answer:
Agreed, B for now, C later. Let's continue.

Informal exploration while the Q8 journal write is blocked, not a verified journal decision.

**A — Local detail only.** Permanent shared milestones and summaries, detailed observations retained on their originating host. Simple, inexpensive and privacy-friendly, but losing a host loses its detailed history.

**B — Shared structured history.** Replicate meaningful structured events across hosts, excluding raw logs and conversations. History and Replay work consistently regardless of where execution happened.

Would you want detailed historical replay to remain available across hosts, or is host-local detail sufficient provided the long-term summaries are shared?

Operator answer:
Agreed, A for now, B later. Let's continue.

Informal exploration while the Q8 journal write is blocked, not a verified journal decision.

**C — Independent, demand-activated host service.** Automatically starts when needed by a workflow, driver, Station or live reader. Remains running while producers or consumers need it, drains pending events before shutdown, and supports persistent mode.

I'd favour **C**, sharing the lifecycle infrastructure we just discussed for the live reader. The recorder and reader would remain logically independent: closing the browser wouldn't stop recording while workflows are active.

This would also mean that running `/fr-goal` manually, without launching a wave or opening the dashboard, could automatically contribute to History.

Would you go with C, or would you prefer a permanently running service on your development machines?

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

<!-- fr:journal kind=decision scope=epic id=import-reader created=2026-12-29T08:11:00+00:00 imported=epic:fr-operations#optional-live-reader -->
### import-reader · decision · Offline reports with optional live reading

The operator resolved fr-operations Q7 (D7): generated reports work offline. The optional local reader is read-only, independent of the driver, and includes manual workflows. Show disconnection, keep last observations visibly stale, and keep logs and transcripts out of reports.

<!-- fr:journal kind=decision scope=epic id=import-reader-mode created=2026-12-29T08:11:11+00:00 imported=epic:fr-operations#host-reader-lifecycle -->
### import-reader-mode · decision · Per-host live reader preference

The operator resolved fr-operations Q8 (D8): opening triage starts or reuses the reader on demand by default. Allow offline or persistent operation as a per-host preference.
