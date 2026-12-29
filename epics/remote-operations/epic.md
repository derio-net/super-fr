---
issue: derio-net/super-fr#2324
fr_schema: 1
---
# Remote operations

## Brief
Let an authorised operator away from a host see what last happened and how old
that evidence is. Add intervention separately, after read-only observation. This
is the remote boundary of `fr-operations`, not a prerequisite for local reports,
manual workflows or recording. The exploration in `epic-input` guides the next
wayfinding session; the delivery breakdown is deliberately open.

- **Connectivity:** consider optional webhook ingress, outbound host connections
  and a relay deployable on Cloudflare or self-hosted. Keep traffic small through
  selective updates and measure actual costs before making a free-tier claim.
- **Identity and authority:** distinguish human, machine and webhook identities.
  Apply role-based controls per scope and action using the repository and Stations
  authority model. Named profiles are presets, not a second grant of authority.
- **Observation:** reuse the evidence meanings from `operational-observability`.
  Replicate only explicitly authorised, sanitised summaries and significant
  transitions. Authorise access to cached data even when a host is offline.
  Show when each source was last seen. Request permitted detail from the source
  on demand; keep sensitive session material local by default.
- **Control:** carry typed requests to the responsible host. A low-risk investigation
  may wait for reconnection with expiry, cancellation and duplicate protection.
  Consequential actions such as approval, merging, release or destructive recovery
  need a live connection and fresh confirmation. The host checks identity, scope,
  current revision, permissions and gates independently. Distinguish acceptance,
  execution, refusal and an unknown outcome in the audit trail.

Resume wayfinding after reviewing the observation contracts and actual authority
boundaries. Read-only visibility need not wait for autonomous orchestration.



## Vocabulary
- **Relay:** transports notifications, summaries or requests. It is not the executor.
- **Summary:** explicitly selected facts, not a full database or transcript.
- **Mailbox:** holds low-risk requests. A request to prepare a wave cannot authorise
  its start. Prior confirmation does not transfer to a different revision.
- **Disclosure:** a separate permission from collection. Neither sharing a host nor
  knowing an initiative exists entitles a viewer to read it remotely.



## Decisions
| ID | Decision | Journal |
|----|----------|---------|

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals

- No full remote replica, raw transcript feed, arbitrary shell or relay-held host
  credentials. Do not copy environment variables, secrets or private drafts.
- No new approval path or parallel scheduler. Preserve the existing queue, operator
  approvals, placement and privacy rules.
- No mandatory hosting provider, assumed free deployment or execution from a
  notification alone.

