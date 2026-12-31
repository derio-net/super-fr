---
fr_schema: 2
---
# fr Operations

## Brief

Can an operator follow an issue through delivery without continually switching between
sessions, the forge, driver logs and the Orchestrator? Start with the existing local
triage pages. Explore a consistent layout, collapsible sections, honest filter counts
and scope, visible ranking reasons and freshness, and readable history. Separate
observed progress from a session merely being present, and from an agent's assessment.
Show who can act next, what changed, and when information was last available.

The local design explored so far puts Roadmap in the main navigation, alongside
Overview, Issues, Operations, Origins, Architecture and History. Roadmap explains
the priority and progress of features and epics; Issues keeps its own compact filters
and separate pull request view. Use OR within a filter, AND across filters, and show
total and matching counts. Keep completed work out of the default view without
treating missing evidence as completion.

Operations replaces Batches. Its default Flow combines batch rows and workflow
progress with separate PR and queue checks. Keep Kanban available. Follow an item
across stages; inspect it in a shared resizable drawer without losing the list.
History opens on an execution timeline. Replay from a selected point preserves
the selection and distinguishes recorded events from reconstruction and gaps.

Explore continuous work from a prioritised backlog within operator limits. Keep release
safety visible even if planning no longer happens one wave at a time. Distinguish code
landing, release eligibility, a published stable version and completion of outstanding
verification. Explore per-repository limits within shared host capacity and independent
release progress across a scope unless repositories have an explicit dependency.

Keep the local pages useful without event-driven execution, a webhook relay,
remote identity infrastructure or a hosted deployment. Separate observation
from remote delivery and from authority to act.

This chart preserves the original choices. Three independent charts carry the work:

- `triage-experience` goes first: twelve local improvements using evidence already
  available. The shortest route to a whole-wave view is the shell, shared interactions
  and Operations. A live service is not on that path.
- `operational-observability` covers read-only queries for any fr workflow, observation
  quality, local events and history. Detailed collection needs repository permission.
- `remote-operations` covers explicitly authorised replication, scoped access and
  eventually remote requests. Observing a host grants no permission to operate it.

Leave the latter two charts at their design boundaries until their own wayfinding
resumes. These are separate efforts, not children to dispatch from this chart.

Supervision belongs with the existing work, not a fourth epic. The Router (#1656)
assigns tickets within shared host capacity. The Orchestrator (#1730) handles
exceptions, escalation and notifications, not a second merge loop. Reconcile
D1 and D2 with the driver and release owner: checking outstanding gates alone
does not confirm that a stable tag was published. Distinguish the notification
that code landed from the one that Tester and DevOps obligations closed.


## Vocabulary

- **Run:** the workflow followed through its cursor and records, even as the session
  changes. A batch can group several issues; activity on the run need not name one.
- **Station and Router:** as in #1652. A Station is a role, not a workflow or process.
  The workflow determines eligibility; the Router matches tickets to sessions.
- **Orchestrator:** the supervisory role described in #1730, distinct from the session
  driving one run or ticket. Its proposed relationship to product prioritisation is open.
- **Wave:** today's grouping of batches, used for ordering and admission of gated PRs.
  A wave is not a release. One queue serves a repository across waves.
- **Stable release:** a tagged final version. A release candidate (RC) can carry changes
  still awaiting verification. Some obligations hold close-out but not a final.


## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | During stabilisation and until the stable tag is confirmed, admit candidate fixes and changes that add no new stable-blocking gates. Hold unrelated changes that introduce such gates. Development and PR checks can continue within operator limits. A failed or unreadable required gate blocks stable; a deadline prompts investigation, not a waiver. | stable-admission |
| D2 | Target a stable release for each wave. As slots free up, later waves may build and run PR checks, but their PRs introducing new stable blockers stay outside the queue until the prior wave clears and its stable release is published. | wave-release-goal |
| D3 | Use one prioritised Roadmap from exploration through delivery. An initiative can be ranked before its wayfinding chart is published or split into issues. Show its lifecycle stage separately from its priority. | unified-roadmap |
| D4 | A newly created wayfinding chart appears automatically on the local Roadmap as an unranked initiative. Visibility does not publish an issue, commit to delivery or authorise execution. | automatic-roadmap-discovery |
| D5 | The Product Owner, Architect or Orchestrator can suggest dependencies during regular work. Show suggestions separately with reasons and provenance. Only confirmed, applicable prerequisites may constrain execution. | proposed-dependencies |
| D6 | Lifecycle shows each initiative once in its principal stage, with a breakdown of parallel work. The optional Expand workstreams view shows each workstream in its own stage under the same initiative. | lifecycle-workstreams |
| D7 | Keep the generated reports usable offline. An optional, read-only local reader supplies fresh observations and on-demand details to the same UI independently of the driver, including for manual runs. Keep logs and transcripts out of the reports. On disconnection show the last observation as stale. | optional-live-reader |
| D8 | Opening triage starts or reuses the live reader on demand by default. A host may prefer offline or persistent operation. | host-reader-lifecycle |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals

- No second dashboard, scheduler, merger or Station hierarchy. Respect #1652, #1656,
  #1730 and the independent approval boundary from #1798.
- Observing a gate, session or conversational delegation does not grant authority,
  certify a pass or replace a committed workflow handoff.
- No changes to running operations or issue publication in this exploration.

