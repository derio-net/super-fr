---
fr_schema: 4
---
# Triage epic relationships without changing the schedule

Plan 3 of the epics design (`spec:2026-11-29-epics-architect`, R18, R20, R21). The current issue and native links say what remains open. A trusted index says what depends on what. An operator's feature rank and batch schedule are separate decisions. The forge admission and close guards from #2082 stay independent of this read model.

## Requirements

| ID | Requirement |
| --- | --- |
| R18 | Collect qualified native parent and child references and states (including closed children) separately from valid, author-trusted epic index data. Bound detailed reads to likely parents, never every open issue. Unknown, incomplete, failed or unsupported links are not proof of no children. Read pre-26 facts without assuming relationships until recollection. Report closed parents with open children, parents with a nonempty complete set of closed children, and open trusted epics with no matching feature in text and JSON checks. |
| R18a | A currently open parent with outstanding children stays open and unsettled regardless of a historical merged closing PR. Test reopened #1189 with #1191, #1192, #1193 open and #1195 outside a 200-PR window but inside a 1,000-PR window. Preserve PR history, active work and ordinary issue/PR semantics. |
| R20 | Judgements 18 permits a ranked feature to name an epic by judgement key instead of ids; reject mixed keys (even empty ids), malformed keys and epic under older stamps. Keep rank, title, why and start. Derive membership at read time from native children including extras, never index rows. Missing epic or unavailable membership renders no members with `epic not collected`; distinguish a known empty set. Preserve manual groups, old inputs, queue, batch and driver history. |
| R21 | The board warns for each open batch member's direct indexed needs whose issues are open and not covered by an explicit `after` naming a batch holding the prerequisite. Include unbatched needs. An earlier wave alone is no dependency. A closed prerequisite does not warn. No refusal, implicit scheduling, readiness change, forge mutation or live state migration. |

## Design

- Use the existing triage forge boundary in `fr/triage/collect.py`. For both GitHub transports expose relationship hints in bulk (the issue list or a bounded companion read), including parent references so closed parents of open children are discoverable. Deduplicate candidate parents and use the native sub-issue port for exhaustive lists only where indicated. Never follow arbitrary body URLs. Keep collection scope, visibility, truncation and incremental carry boundaries: refresh relationships in refreshed repos, retain untouched repos, drop stale evidence after a failed refresh. No guesses from issue text or PR history.
- In `fr/triage/model.py` give facts schema 26 an explicit unavailable versus complete child list and parent state, and an `epics` collection keyed by parent identity with slug and each sub-feature id, issue and needs. Parse the full untruncated issue body with `fr.epic.index.find_index` only for an identified author trusted by intake login or association using `intake_trusted` and `intake_reason` without label, admission digest or bot-body shortcuts. Reject malformed or untrusted index data without losing native links. Do not copy untrusted text. Maintain old schema readers and refuse unsupported stamps. Respect existing judgements history conversion; stamp new writes 18, never synthesize ids in a stored epic feature or leak a null epic into manual groups.
- Derive the issue stage in `fr/triage/stage.py` without deleting historical PRs. Keep unrelated merged PR handling intact. Share pure relationship queries across `fr/triage/check.py`, `views.py` and `render.py`: resolve members consistently for placement, ranked groups, open counts and next-up summaries. Preserve existing filtering of actionable issues. Report the three sets in `commands/triage_cmd.py` and the structured check result. Keep full repo identity when joining; do not conflate like numbers. A known open child can prove an inconsistency, but incomplete or unknown states never prove completion.
- Show a nonblocking, escaped warning next to the relevant batch with the dependent and every outstanding need, in deterministic order. Use the existing batch lifecycle; match by repo and issue, not slug alone. Only positive open evidence warrants a warning. A covered need is still open for the independent readiness rule. Never change the driver, enqueue anything, edit live judgements, close issues or change labels to reconcile recommendations.
- Document relationship semantics in the relationship section of `docs/epics.md` and the triage explainer, keeping wayfinding and its handoff out of scope. Use a minor fragment. Keep #1658 and #1652 open; the sole draft closes #2083. No member issue is a phase tracking issue.

### Evidence precedence and visibility

On an incremental refresh, reconcile both directions by qualified identity. A fresh issue state or exhaustive native read supersedes carried state, whether the parent or child repo was refreshed. A fresh change of parent invalidates contrary carried membership, not the fresh link. If either endpoint was due for refresh and failed, or fresh evidence conflicts, mark the disputed evidence incomplete and never infer completion; retain positive open evidence. Do not fetch out-of-scope repositories or expose their private references on a board. Check a feature's epic key in `triage/privacy.py` `state_keys` even when no issue or judgement names it: public state must refuse private or unreadable epic-only references. Exercise both partial refresh directions, reparenting, failed reads and the public/private case.

For an open issue with positive parent evidence (including a nonzero count hint), outstanding **or unknown** children prevent an old merge from settling it. An open PR still yields its active stage, then ordinary labels and backlog apply. Keep normal stage precedence for unrelated issues without parent evidence, including older facts. The previous PR remains linked. Test concurrent active work and a failed native read.

## Design shape

```text
issue list + native links → parent and child states → check sets, stage, ranked members
trusted full issue body → find_index → sub-feature issues and needs
open batch + unmet needs − explicitly covered batches → board warning only
```

## Verification

strategy: candidate
gate: developer

Amend the existing `epic-triage` row, not a duplicate. Cover the two actual history windows, old and new schemas including round-trip driver events, unknown versus empty and failed refresh, closed parents, untrusted or admitted-only authors, bounded requests, native extras, unavailable groups, unbatched and explicitly covered needs, earlier waves and closed prerequisites. Extend `tests/scenarios/epics.sh` with an offline installed-candidate fixture and inspect the rendered board for membership, unavailable notes and warnings. Use the bounded local tier with at most two workers and `tests: ci`. No live rollout or post-merge action. Independent review packet to the orchestrator before delivery; approval and merge are the operator's.

`triage-reopened-parent` separately protects R18a: increasing the PR window cannot turn an open parent's unfinished work into settled work. It binds the installed scenario to this run; `epic-triage` remains the original design's group and order claim.

## Test Plan

Nothing to walk after merge: the installed offline candidate, rendered board inspection and CI cover this read-only change before merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-epic-triage--epic-triage | `derio-net/super-fr` | `2026-12-batch-epic-triage--epic-triage` | — |
