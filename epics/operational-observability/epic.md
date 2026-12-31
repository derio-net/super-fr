---
issue: derio-net/super-fr#2323
fr_schema: 2
---
# Operational observability

## Brief
Answer whether work is advancing, waiting or blocked, for a single manual run as
well as a whole wave. The proposed `fr observe` interface gives people and agents
the same scoped evidence as the triage UI. Keep it independent of triage. Reuse
the existing answers about run state, waits, readiness and capacity; observing
work neither claims a ticket nor changes a slot.

The discussion preserved in `epic-input` sets the following direction:

- Connect runs and workflow steps to named sessions and subagents, PR checks,
  queue combinations and retries. Keep each observation tied to its source, time,
  attempt and revision where known. Distinguish an unavailable source from inactivity.
- Show a summary first, then tasks, files and tests, then permitted local logs or
  visible conversations on demand. Collect basic fr activity locally by default.
  Require repository permission for detail and separate permission for replication.
  Authorise the reader's scope before computing counts, links or histories.
- Let a workflow, driver, Station or reader activate a shared host service. Closing
  a browser does not stop recording active work. Keep browser access local and
  authenticated. Support persistent operation and drain pending events before idle
  shutdown. Event delivery should not depend on a working driver.
- Keep detailed history on the originating host initially, with compact milestones
  and summaries shared only where permitted. Later, consider sharing structured
  events, not raw logs. Start with repository and activity-specific stall thresholds;
  use historical baselines only when coverage is sufficient.
- A notification wakes the relevant consumer to check authoritative state. Combine
  repeated notices and retain periodic reconciliation. A suspected stall warrants
  investigation by the Orchestrator, not an automatic intervention.

Resume wayfinding here after reviewing what `triage-experience`, Stations and
the existing driver actually provide. Decide the delivery cuts then, not now.



## Vocabulary
- **Presence:** a session exists. **Activity:** something happened, such as a tool call.
  **Progress:** evidence that work advanced. **Outcome:** a recorded result.
- **Wait:** a known dependency with an owner and wake condition when available.
  **Suspected stall:** expected progress is overdue. **Unknown:** observations are
  missing or too old to judge either.
- **Reader:** supplies authorised current detail. **Recorder:** retains transitions
  independently of open browsers. Neither owns workflow or queue state.



## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | Keep offline reports and an optional independent read-only reader for live and manual work. Mark disconnected observations stale and keep logs and transcripts out of reports. | import-reader |
| D2 | Start or reuse the reader on demand by default, allowing a host to choose offline or persistent operation. | import-reader-mode |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals

- No second Router, approval mechanism or scheduler. Keep the existing lease holder
  responsible for driver decisions. Supervision and recovery belong with #1730.
- No dependency on hosted services or remote access. No high-frequency telemetry
  in shared Git history. No unrestricted host-wide access to other scopes.
- No child breakdown, feature specs or dispatch until this chart is revisited.

