---
fr_schema: 4
---
# Chart an epic with fr-wayfinding — offline authoring candidate

Part of derio-net/super-fr#2084; Refs derio-net/super-fr#1658. Implements Design H plan 4 of `2026-11-epics-kind-and-verbs` (R22–R25), bounded by the W2 mandate. The chart is a decision index for several independently deliverable features, not another feature run. Build alongside #2083 without importing or integrating its changes. Never use a private incoming brief.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Ship an original harness-neutral `fr-wayfinding` authoring skill. Enter isolation first, read placement and policy, scaffold before recording the verbatim redacted epic discovery input, explore, chart vocabulary, short brief, decisions, independent S rows with Needs and Builds, Q rows with Blocks and non-goals. Support resume without duplicate input or reused IDs. No chart-time spec, requirements, acceptance, code or run. |
| R2 | Ask one consequential question at a time with options and tradeoffs. Immediately journal the actual question and answer in that session before another append, then point the D row to that decision. Preserve IDs on supersession or withdrawal. Never count defaults, timeout, relay, prior answers, inferred intent, advisory verification or invented headers as observed proof. Park unresolved questions explicitly. Import only from a checked source entry, without operator attribution. |
| R3 | Give a complete offline stopping point and an independently authorized publication path: redaction and review, check, preview, confirm effects, publish, check, draft review and republish edits, recovery and placement-specific boundaries. Offer #2083 the operator-ranked Feature using epic instead of ids; no state or unsupported interface means print only. No collection, batch or scheduling changes. |
| R4 | Redirect multi-subsystem brainstorming before spec creation. After chart review and landing, hand only eligible children to fr-brainstorming in Needs order. In fr-goal, fr-brainstorming and fr-plan require `fr epic check <slug> --ready S<n>` before a child question or planning, stopping on failure. Read the chart, link the new spec and cite implemented decisions; never rewrite frozen specs. |
| R5 | Credit Matt Pocock’s wayfinder (MIT) without depending on it. Make the skill discoverable through all existing installer paths, generated mirrors and README. Cover it in operator docs; exercise authoring, evidence and readiness on fictional data. |
| R6 | Rehearse the #1652 conversion design only synthetically, including traceable handling of source labels outside the D grammar, two frozen specs, child order and related work. Keep live publication and released-build proof separate and outstanding. |

## Design shape

```text
several subsystems → fr-wayfinding → isolated epic + input → explore
  one question → one immediate journal decision → stable D row
  unresolved → Q blocks S; split outcomes into S rows with Needs
  offline check → stop for review
  separately authorized publication → check → review edits → refresh
  ranked Feature handoff; after landing → --ready per child → fr-brainstorming
```

## Design

1. Write `plugins/super-fr/skills/fr-wayfinding/SKILL.md` as a runnable protocol over `fr epic` and `fr journal`, not a new engine. Verify attribution against `mattpocock/skills` revision `6634aff3416b6cd9cc6ac825ab68349096ff35eb`, `skills/engineering/wayfinder/SKILL.md` and MIT LICENSE. No upstream dependency. Distinguish a new chart from a checked-out existing chart and reject a closed one. Use the actual create paths, avoid shell interpolation of input, and keep the raw journal out of the public brief. A tool call confirming publication is not a design answer. A real decision needs a fresh matching interactive exchange, not merely a successful CLI exit: the verifier only checks the answer window since the latest disk entry. Retain the Q and report any refusal; distinguish an unobservable claim from verification. Document how to reconcile an interrupted append and dangling row without a second answer or duplicate append.
2. Follow `docs/epics.md` as shipped, not the original repo-only assumptions. Repo: journal command commits its own entry; commit the chart, check both, review together. Quiet/stealth: create, journal and save land separately on the placement branch; get write authority first, use edit/copy/save, reconcile stale copies, never edit that tree directly. No empty product PR. Offline skips forge reads, not placement pushes. Stealth never exposes the tracking location or publishes. Respect disabled tracking, issue or git policy. With authority only, follow preview, irreversible publication, check, review and refresh on edits. Keep parent open. Use the #2083 contract `epic: <repo-name>#N` with operator rank/title/why/start rather than membership. Only through a compatible authorized triage handoff; absent state means print, not create. A wave or explicit after never proves readiness. Stop if a need is open or unreadable or a Q blocks. Include the `epic: <slug>#S<n>` and `epic:<slug>#D<n>` forms.
3. Pin the canonical offline authoring candidate and send it to t150 before using it. Notify t1d7 of the interface. Hold the R4 shared skill changes in a separate commit until S3 maps reservations. Use existing installer discovery and sync scripts; cover the new skill only in the wayfinding portion of `docs/epics.md`, update other affected pages and add a minor fragment. No relationships edits. No integration before #2083 lands; no deliver or PR without explicit t150 clearance. No live installs, triage writes, publication, issues, notices, permissions, approvals, ready transitions, merges or operations in this run. Only own fr-mediated workflow artifacts and ordinary feature branch. Only native fr-goal reviews and executor.
   S3 has mapped reservations: separate R10/R24 paragraphs only, no workflow or station edits. #2083 targets judgements 18 and facts 26, not shipped at this base. Do not write either. Native children give membership, not the trusted index (which supplies Needs). Missing or unavailable is “epic not collected”, not a known empty set.
   Limit edits of `docs/epics.md` to wayfinding. Also cover the skill and link to that guide in `docs/explainers/fr-brainstorming-and-plan.md` for README discovery. Add the CLI skill summary, README summary source, OpenCode command and covered CLI stamp. If independent systems emerge after a feature gate opens, park that run blocked, report its ID, and use a distinct chart workspace and session; do not emit a fictitious spec, answer that gate with chart questions, or resume it as a different child. Redirect before starting a feature run when known at intake. Check status and the target itself before handoff: skip delivered, frozen or closed work even if its prerequisites pass, resume existing work rather than duplicating it, and stop on unknown delivery. Recheck readiness before child work.
4. Exercise CLI behavior in temporary repositories with only disposable local origins. Synthetic conversion: preserve D1–D15, record source D0 → D16 and Split → D17 by name and import from a fictional counterpart of `spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1`; inspect the source, not a purported answer. Preserve S1 and S2 frozen, map #1653–#1656 to S1–S4, #1730 to S5 needing S4, #1657/#1659 as related only, not a dependency via #1658. Do not write real epic data. CI exercises imports, missing and conflicting attribution, supersession, open questions, dependency refusal and eligible child, not fake operator proof. Separately exercise a fresh real interactive question on a fictional choice after pinning. Report a missing answer or an advisory as unproven, never substitute a fixture for it.

## Verification

strategy: candidate
gate: developer
gate: wayfinding-live-answer=tester
- wayfinding-live-answer: live — only an interactive operator using the released skill can prove its question-to-decision handoff

Use bounded checks and the CI scenario `tests/scenarios/wayfinding.sh` in a disposable repo. Protected candidate walk at delivery only. The existing `epic-wayfinding-skill` and `epic-forge-live` rows are amended, not duplicated. Neither issue closes here.

## Test Plan

- Pre-merge (`wayfinding-decision-trail`): run the installed CLI in a disposable repository. Exercise redacted discovery, traceable imports, missing source and conflicting attribution refusals, supersession, synthetic conversion labels, unchanged frozen children, and blocked vs eligible outcomes. Confirm a delivered child can have green prerequisites without needing a new spec.
- Pre-merge (`epic-wayfinding-skill`): confirm CLI discovery, mirrors, installer delivery in isolated prefixes, README links and neutrality. Review the actual question, redirect and child eligibility protocol. After sharing the pin, try a separate fictional choice in a disposable repository with a real interactive operator. No answer or an unobservable answer leaves proof outstanding.

- [tester] (rows: wayfinding-live-answer) After all four plans land, separately authorized operator uses the released skill in a disposable repository to confirm one fresh interactive choice matches its journal and chart, and an unanswered question does not become a decision. No synthetic or candidate run discharges this proof. The older `epic-forge-live` walk separately owns preserved surrounding #1652 text, index, links and collected membership.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-wayfinding-candidate--wayfinding | `derio-net/super-fr` | `2026-12-wayfinding-candidate--wayfinding` | — |
