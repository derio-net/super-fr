---
issue: derio-net/super-fr#2309
fr_schema: 2
---
# Triage experience

## Brief
Follow one issue through delivery without switching between sessions, the forge,
driver logs and the Orchestrator. Improve the existing local reports rather than
adding another dashboard. Put Overview, Roadmap, Issues, Operations, Origins,
Architecture and History in the same place on every page as each becomes available.

Start with the shell and real issue interactions. S1, S2 and S3 give the operator
a whole-wave view. S4 can proceed alongside S3; S5 joins them. This is a priority,
not a scheduling rule. No child waits for the `operational-observability` service
or `remote-operations`. The originating chart is `fr-operations`.

Use the evidence already available. Name the source, age, next actor and reason for
waiting. A live session does not prove progress. An unreadable source does not prove
absence, completion or a stall. Keep private observations out of shared reports.

The page mockups are in `mockups/` beside this file, with an index of which ones to build
from. They show the intended density, hierarchy and layout. A later operator decision in a
sub-feature's spec wins over a mockup.



## Vocabulary
- **Scope:** a repository or group being triaged. An issue number alone is not
  unique across repositories. Keep selections and preferences scoped accordingly.
- **Initiative:** work that can start as a chart and later have a tracked epic or
  group of issues. Rank expresses importance, not execution order or readiness.
- **Workstream:** independently progressing work within an initiative. Parking
  explains a pause without erasing the stage at which it happened.
- **Follow:** a durable local pin, independent of the inspector and notifications.
- **As of:** the time a historical view describes. Distinguish recorded state,
  reconstruction and unavailable evidence, never filling gaps with today's state.



## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | Prioritise initiatives on one Roadmap before or after issue publication, with lifecycle separate from rank. | import-roadmap |
| D2 | Show new wayfinding charts locally as unranked initiatives without publishing or authorising delivery. | import-discovery |
| D3 | Show suggested dependencies separately, with source and reason. Only confirmed, applicable prerequisites constrain execution. | import-dependencies |
| D4 | Show one card per initiative by default. Expand workstreams optionally to see each in its own stage. | import-workstreams |
| D5 | Generated reports work offline. Live detail is optional and read-only; show disconnection and never embed logs or transcripts. | import-reader |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | triage-shell | #2310 | | Consistent wide layout, navigation, typography and source dates. Remember section folds across refreshes. Replace Backlog with Overview: attention, active waves, next work and folded changes. |
| S2 | triage-interactions | #2311 | S1 | Inspect a real issue without losing list position. Share the resizable drawer, deep links, keyboard controls, small-screen return path, compact filters and saved views across reports. |
| S3 | wave-operations | #2312 | S2 | Replace Batches with Operations, preserving links and Kanban. Default to Flow by wave with issue membership, workflow and session evidence, PR versus queue CI, wait owner, dwell and gate holds. Summarise infrastructure, landed work and repetitive activity. |
| S4 | issue-filters | #2313 | S2 | Separate issue and PR searches. Expose Not done, Awaiting live, parking reasons, duplicates and debt. Support grouping, sorting, OR within a filter and AND across filters, with total (matching) counts. |
| S5 | follow-delivery | #2314 | S3, S4 | Follow issues, batches, PRs and waves across pages, refreshes and rebatching. Keep issue identity distinct from shared batch progress and show when work moves, finishes or becomes unavailable. |
| S6 | roadmap-priority | #2315 | S2 | Give Roadmap its own tab. Reconcile charts, features and tracked epics without duplication. Explain rank, ties, rationale, parking and assessment age separately from collection. Hide completed work by default, not unknown work. |
| S7 | roadmap-lifecycle | #2316 | S6 | Show stage-specific progress from exploration through verification and completion. Expand workstreams without inflating initiative counts. Preserve stage while parked and distinguish merged from verified. |
| S8 | roadmap-dependencies | #2317 | S6 | Inspect prerequisites, downstream impact and affected workstreams. Distinguish satisfied, blocking, unknown and proposed links, with evidence. Neither a common wave nor a suggestion proves a dependency. |
| S9 | history-timeline | #2318 | S3 | Open History on scoped execution intervals. Expand parallel lanes where recorded. Replay from a selected time in Flow or Kanban, keeping the historical inspector, coverage gaps and folded changes in context. |
| S10 | history-comparison | #2319 | S9 | Compare waves or periods using measured values and coverage. Search the Archive and return to the same historical context without treating missing measures as zero. |
| S11 | origins-freshness | #2320 | S1 | Separate collection, classification coverage and render dates. Expose unclassified work and the refresh path without suggesting that rendering reclassifies defects. |
| S12 | architecture-coverage | #2321 | S1 | Break down Other by observed paths or components and expose residual coverage. Date authored narratives and separate taxonomy changes from measured growth without rewriting history. |
| S13 | mockup-alignment | #2420 | S3, S4, S5, S7, S8 | Bring Overview, Roadmap, Issues and Operations in line with the mockups: summary tiles and a wave progress bar, one-line attention rows with an action, compact tables instead of tall cards, and routine warnings folded out of the first screen. Keep every later operator decision. Compare each page with its mockup at desktop and phone width and ask the operator about real conflicts. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals

- No new collector, scheduler, driver changes, live job instrumentation or remote deployment.
- No ranking by the renderer, inferred permissions, gate passes or execution from cards.
- No fabricated timings or issue-level progress inferred solely from another batch member.

