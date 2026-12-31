<!-- fr:journal-schema=8 -->
# Journal: triage-experience

<!-- fr:journal kind=discovery scope=epic id=epic-input created=2026-12-29T08:09:37+00:00 input=true -->
### epic-input · discovery · Operator input and exploration from fr-operations

Operator input, selected excerpts from the fr-operations exploration:

“I keep switching between the sessions, GitHub Actions tab, the driver logging terminal and the Orchestrator to see what they're doing and whether they're actually working or stuck.”
“The former. Let's rename Batches to Operations.”
“Timeline primary, Replay complementary. Nice work 🙂”
“Roadmap, and yes, let's make it a top-level entry.”
“A with the optional Expand workstreams. Let's see what that would look like.”

Informal exploration before chart questions, not a verified journal decision. Retain the earlier triage-experience input unchanged as the original proposal.

I'd consider splitting it further:

- **S1 — Application shell:** consistent navigation, layout, typography, collapsible sections, persistent preferences and Overview.
- **S2 — Shared interaction components:** inspector, compact filters, saved views, keyboard navigation and deep links.

That would give us 12 features instead of 11, but improve parallelism and reduce the risk of a large foundational PR.

**Would you prefer the 12-feature split?** I'd lean towards it.

Operator answer:
Agreed, let's go with the 12-feature split. Let's continue.

<!-- fr:journal kind=decision scope=epic id=import-roadmap created=2026-12-29T08:10:08+00:00 imported=epic:fr-operations#unified-roadmap -->
### import-roadmap · decision · One ranked Roadmap

The operator resolved fr-operations Q3 (D3): initiatives can be prioritised before issue publication or decomposition. Use one Roadmap with visible lifecycle stages from exploration to delivery.

<!-- fr:journal kind=decision scope=epic id=import-discovery created=2026-12-29T08:10:19+00:00 imported=epic:fr-operations#automatic-roadmap-discovery -->
### import-discovery · decision · Automatic local initiative discovery

The operator resolved fr-operations Q4 (D4): show new wayfinding charts automatically as unranked initiatives on the local Roadmap. This neither publishes issues nor authorises delivery.

<!-- fr:journal kind=decision scope=epic id=import-dependencies created=2026-12-29T08:10:29+00:00 imported=epic:fr-operations#proposed-dependencies -->
### import-dependencies · decision · Separate suggested and declared dependencies

The operator resolved fr-operations Q5 (D5): the Product Owner, Architect and Orchestrator can suggest links. Keep them distinct with reasons and provenance; only confirmed, applicable prerequisites constrain execution.

<!-- fr:journal kind=decision scope=epic id=import-workstreams created=2026-12-29T08:10:39+00:00 imported=epic:fr-operations#lifecycle-workstreams -->
### import-workstreams · decision · One initiative card with optional expansion

The operator resolved fr-operations Q6 (D6): show one initiative card with a breakdown by default and optionally expand its workstreams into their own stages.

<!-- fr:journal kind=decision scope=epic id=import-reader created=2026-12-29T08:10:50+00:00 imported=epic:fr-operations#optional-live-reader -->
### import-reader · decision · Offline reports with optional live reading

The operator resolved fr-operations Q7 (D7): generated reports work offline. The optional local reader is read-only, independent of the driver, and includes manual workflows. Show disconnection, keep last observations visibly stale, and keep logs and transcripts out of reports.
