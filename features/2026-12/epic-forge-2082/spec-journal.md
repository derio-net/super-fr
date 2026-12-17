<!-- fr:journal-schema=5 -->
# Journal: 2026-12-epic-forge-2082

<!-- fr:journal kind=discovery scope=spec id=issue-2082 created=2026-12-17T14:43:38+00:00 input=true -->
### issue-2082 · discovery · Epics 2/4: publish the issue index, link native children and protect open parents

Part of #1658 under #1652. [Design H, plan 2 — R12–R17](https://github.com/derio-net/super-fr/blob/fr/features/2026-11/epics-kind-and-verbs/spec.md). #1820 delivered the offline foundation, not this work. #1950 added quiet/stealth storage. Use today's layout and forge policies, not the pre-cutover paths in the original spec.

## Deliverable
- Implement the forge operations for attaching/listing children and reading a parent on both GitHub transports. On unsupported forges publish plain issues with explicit parent references and report unchecked links. Respect disabled issue writes.
- Preview and apply idempotent epic publication: create only missing issues and links, persist IDs, render a bounded index, preserve author text outside it, detect drift and refuse missing required relationships. Respect placement, write permissions and default-branch restrictions.
- Protect **any** parent with open children from direct closure and closing keywords across active brief, PR, deliver and close-out paths. Emit references instead. Reject treating parents or trusted epic indexes as deliverable run/batch members. Don't resurrect archive PR paths removed by #1952.

## Acceptance
Exercise both transports, unsupported and disabled modes, repeated publication and partial failure recovery. In a fixture based on #1189 and #1195, a child can ship but its open parent cannot be closed. Test the direct and keyword paths, including the final child case; no automatic parent closure. Cover epic-issue-index, epic-sub-issues and epic-close-invariant. Provide a usable parent/child read for plan 3 without relying on unshipped facts.

#1657 should reuse this port for **non-epic** splits. Keep #1658 open; the production publish walk belongs after plan 4.

<!-- fr:journal kind=decision scope=spec id=drift created=2026-12-17T14:43:38+00:00 decided_by=operator -->
### drift · decision · Stop on a third version

Round 1 question 1: stop. Show the difference; require explicit reconciliation before retrying.

<!-- fr:journal kind=decision scope=spec id=quiet created=2026-12-17T14:43:38+00:00 decided_by=operator -->
### quiet · decision · Restrict product default branch writes even in quiet

Round 1 question 2: restrict. Missing numbers require a known non-default branch; complete IDs permit refresh.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-12-17T14:43:38+00:00 decided_by=operator -->
### verification · decision · Candidate with developer gate

Round 1 question 3: candidate. Focused offline tests here, installed walk owed on an authorized protected checkout before delivery. Production walk after plan 4 only.

<!-- fr:journal kind=discovery scope=spec id=s4-boundary created=2026-12-17T14:43:38+00:00 -->
### s4-boundary · discovery · S4 owns all 425 paths of #2080 at a64be175

Independent implementation first. No S4 path until landed and separately coordinated. Only private local quiet metadata, no publication, external writes, claims, driver or queue changes.
