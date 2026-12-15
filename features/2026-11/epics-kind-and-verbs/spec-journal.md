<!-- fr:journal-schema=5 -->
# Journal: 2026-11-29-epics-architect

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-11-29T01:17:14+00:00 input=true -->
### brief · discovery · Operator brief: issue 1658 and the request

Operator request (2026-11-29): Specify derio-net/super-fr#1658: epics as a first-class fr artifact, plus an Architect skill that writes them. A registered, versioned artifact kind with an `epic` journal scope; say how an epic relates to triage feature groups and to waves, and whether an epic replaces the issue body or links to it; harness-neutral skill prose. Scope: the spec only, delivered as a draft PR.

## Issue: Epics as a first-class fr artifact, and an Architect skill that writes them (fr-wayfinding / fr-architect / fr-design)

Part of epic #1652: the epic's **Architect** station needs its own skill and its own artifact.

## Problem
fr has features (one spec → one plan → one PR) but no **epics**. Designing #1652 exposed the gap twice:
- The epic's architecture (vocabulary, decisions D0–D15, the order of S1–S4) was first written as "Part I" of the S1 *spec*, a spec carrying the design of other specs. That was a workaround; it was removed, and the architecture now lives in #1652's body.
- Splitting work loses the children (#1657): nothing in fr records that a set of features belongs to one design.
- `fr-brainstorming` is a feature skill (one spec, requirements, acceptance rows). Running it on an epic forces either a giant spec or the workaround above.

## Proposal
1. **An `epic` artifact kind** — e.g. `docs/superpowers/epics/<slug>.md`, placement-bound like specs, with an `epic` journal scope. Sections: brief, vocabulary, decisions (`D<n>`, each an operator answer), sub-features (slug, issue, needs, status), non-goals. A registered, versioned kind with a structure validator.
2. **Structural links:** every sub-feature names an issue that is a native sub-issue of the epic's issue (#1657); a feature spec born from an epic names it (`Epic: <slug>`) and the decisions it implements; the epic's triage `Feature` groups them.
3. **An Architect skill** that writes epics: explores the codebase, asks the decision questions, writes the epic, files the epic issue, sub-issues and triage feature, then hands each sub-feature to `fr-brainstorming` in dependency order. `fr-brainstorming` stays reserved for features and hands off to the Architect when a brainstorm turns out to be epic-sized (several independent subsystems).
4. **As a workflow** (S3): an epic-shaped workflow whose steps declare the Architect station, so under `staffing: stations` (S4) an Architect session owns it.

## Prior art: Matt Pocock's `/wayfinder` (MIT)
`mattpocock/skills`, `skills/engineering/wayfinder/SKILL.md`: "Plan a huge chunk of work (more than one agent session can hold) as a shared map of decision tickets on your issue tracker, and resolve them one at a time." The **map** is one issue labelled `wayfinder:map` and is the canonical artifact; its **decision tickets** are child issues, each one question sized to one agent session; the map body is an index (*Destination*, *Notes*, *Decisions so far*, *Not yet specified*, *Out of scope*), never a store. It plans by default (decisions, not deliverables) and hands off when the way is clear.

That is what #1652 did by hand (epic issue + sub-issues), so the Architect skill should **wrap or copy `/wayfinder`** rather than invent one (#1659 decides wrap vs copy). Open design point: whether fr's epic artifact is a file under `docs/superpowers/epics/` or the map issue itself plus an `epic` journal, as wayfinder makes the tracker canonical. Decision tickets map onto fr's `D<n>` decisions; the destination of each sub-feature is a spec handed to `fr-brainstorming`.

## Name (open)
Candidates: `fr-wayfinding`, `fr-architect`, `fr-design`.
- `fr-wayfinding` reads as an activity, like `fr-brainstorming` and `fr-debugging`, and is the operator's own word for the Architect's work; the station stays "Architect".
- `fr-architect` names the role, matching the S4 station; skills today are named for activities, not roles.
- `fr-design` collides with every spec's `-design.md` suffix.
Recommendation: `fr-wayfinding` (skill = activity, station = role), wrapping `/wayfinder`. The operator decides.

## First use
Once it exists, #1652's architecture section becomes the first epic file, and #1653–#1656 are linked to it.



## Comment

## Invariant: an epic carries no deliverable and closes only with its last child

The repo has exactly three issues with sub-issues today: #1189, #1318 and #1652. One already breaks the invariant: **#1189** was both an ask of its own and the umbrella of the 2026-10-13 audit's follow-ups; PR #1195 delivered the ask and its `Closes #1189` closed the umbrella "completed" on 2026-10-14, while #1191–#1194 are still open. That is the failure #1189 itself reported ("asks narrowed, issue closed anyway"), one level up.

Wayfinder avoids it by construction (the map is an index, never a deliverable). For fr:
- An epic issue holds no deliverable of its own; an ask found while charting it becomes a child.
- fr refuses to write `Closes #N` (PR body, batch dispatch, close-out) when #N has open sub-issues, and says to use `Refs #N` or close the children first.
- The epic closes when its last child closes (by the close-out that closes that child, or a check in `fr triage check`'s sets: "epic closed with open children" / "epic whose children are all closed").


## Comment

Prior art on Pocock's skills already exists on a parked branch, `claude/intelligent-mendel-98jjtr` (2026-10-10). It holds two things:

- **Design spec:** [`2026-10-10-pocock-workflows-design.md`](https://github.com/derio-net/super-fr/blob/6a32cb39c/docs/superpowers/specs/2026-10-10-pocock-workflows-design.md) — Matt Pocock's skills as fr-tracked workflow shapes (draft; the run stopped at spec-review). It covers how fr would drive the `disable-model-invocation` orchestrating skills and the stage mapping. It reads `mattpocock/skills` at commit `49dd158` (v1.3.1) and predates `/wayfinder` landing in this discussion.
- **Companion page, "fr meets Pocock":** [`2026-10-10-pocock-workflows-companion.html`](https://github.com/derio-net/super-fr/blob/6a32cb39c/docs/superpowers/specs/2026-10-10-pocock-workflows-companion.html) — a stage-by-stage comparison (compatible / opposite in spirit / enhancing). It was a Claude artifact, now committed beside the spec. It is a standalone HTML page, so download it to view it rather than reading the blob page.

Relevance here: the spec's finding that Matt's orchestrating skills (`wayfinder` is on its list) cannot be invoked by an agent bears directly on the wrap-vs-copy question (#1659). The comparison's central point, that fr's refusals and journals can sit under Pocock's checkpoints, applies to the Architect station too.

Branch: https://github.com/derio-net/super-fr/tree/claude/intelligent-mendel-98jjtr. No PR is open for it.

<!-- fr:journal kind=decision scope=spec id=q1-name created=2026-11-29T01:17:14+00:00 decided_by=operator -->
### q1-name · decision · The skill is fr-wayfinding

Asked: fr-wayfinding, fr-architect or fr-design. Answer: fr-wayfinding. The station stays Architect.

<!-- fr:journal kind=decision scope=spec id=q2-home created=2026-11-29T01:17:14+00:00 decided_by=operator -->
### q2-home · decision · The epic file is the record; the issue body is a rendered index

Asked: file with rendered index, file with a link only, or the issue body as the record. Answer: file; issue is an index fr renders between markers.

<!-- fr:journal kind=decision scope=spec id=q3-scope created=2026-11-29T01:17:14+00:00 decided_by=operator -->
### q3-scope · decision · Sub-issues, the close invariant, the triage feature group and the 1652 conversion are in scope

Asked which of four additions belong in this feature. Answer: all four: native sub-issues, the close invariant, the triage feature group, converting #1652.

<!-- fr:journal kind=decision scope=spec id=q4-wayfinder created=2026-11-29T01:17:14+00:00 decided_by=operator -->
### q4-wayfinder · decision · The skill is fr-native and credits wayfinder

Asked: fr-native with credit, a vendored copy, or a wrapper. Answer: fr-native, credited; no upstream dependency. #1659 keeps the general wrap-or-copy question.

<!-- fr:journal kind=decision scope=spec id=q5-verification created=2026-11-29T01:17:14+00:00 decided_by=operator -->
### q5-verification · decision · Verification is candidate with one live row

Asked the standing verification question. Answer: candidate, plus one post-merge live row for native sub-issues and the rendered index on a real forge, gate tester.

<!-- fr:journal kind=decision scope=spec id=q6-decisions created=2026-11-29T01:17:14+00:00 decided_by=operator -->
### q6-decisions · decision · A decision is a journal entry first; the file follows

Asked how D<n> change after writing. Answer: each decision is an operator-answered journal entry, the file row names it, a change appends a superseding entry and edits the row in the same commit.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R16's mechanism was false: closing_ref has one caller; two writers spell Closes themselves

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R18 named facts schema 9; facts are at 22

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · R20 was silent on Feature.epic in a file stamped below 15

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R25 edited an archived spec

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R25's imported decisions would claim operator answers

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · supersede and withdraw had no carrier in the journal grammar

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · R5's reason was wrong and the Design shape missed the scope's other homes

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · R9's cross-file checks did not fit a one-file validator; the previous-release test was unspecified

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · An epic is edited by many branches, which quiet and stealth feature roots cannot hold

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The drift check had no stated reference and an unmerged publish is not undone

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R21 had undefined cases and trusted any issue body

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · R16 guarded closing lines only while fr also closes issues directly

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Epics without issues left R10, R11 and R19 undefined

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The skill no longer filed the triage feature the brief asked for

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · R26 had no Test Plan line; create and render had no behaviour; smaller mismatches

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · Too large for one plan; R21 went past the brief

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=finding scope=spec id=s17 created=2026-11-29T01:24:51+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · R18 did not bound the cost of reading sub-issues

Raised by the independent spec reviewer; see the review entry.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-11-29T01:24:51+00:00 -->
### spec-review · review · independent spec review: 17 findings, all in scope, all fixed in the spec

Checked the spec against the recorded decisions, the code it names, the repo rules and itself. Verified the Background's code references. Not verified: the forge's sub-issue routes (no network read).

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R16's mechanism was false: closing_ref has one caller; two writers spell Closes themselves

R16, Background and Design E rewritten: each writer gets the parent fact where it already gets its facts; closing_ref unchanged; the close-out trust rule follows.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R18 named facts schema 9; facts are at 22

R18, the Design shape and the Test Plan say 23, and R18 states how a file below 23 reads.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: R20 was silent on Feature.epic in a file stamped below 15

R20 refuses it naming schema 15, names the key's form, and says what an uncollected epic renders.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R25 edited an archived spec

R25 and R9 leave the archived S1 spec alone; status scans live and archived specs.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R25's imported decisions would claim operator answers

R5 and R6 add the `imported=` token; R25 uses it.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: supersede and withdraw had no carrier in the journal grammar

R5 adds `supersedes=`; R6 and R7 use it; Design B names `decided_by`.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: R5's reason was wrong and the Design shape missed the scope's other homes

Design B states the real reason (closed JournalScope); the shape adds journal_cmd.py and artifacts/__init__.py and says ops/trust.py is unchanged.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: R9's cross-file checks did not fit a one-file validator; the previous-release test was unspecified

Cross-file checks moved to `fr epic check` (R3, R9); the test pins the three readers.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: An epic is edited by many branches, which quiet and stealth feature roots cannot hold

R1 limits the feature to the repo placement; the verbs refuse elsewhere; out of scope lists it.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The drift check had no stated reference and an unmerged publish is not undone

R13 accepts the checkout's or the default ref's render; R12 states there is no undo; R22 republishes after a review edit.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R21 had undefined cases and trusted any issue body

R21 is now a board warning; R18 takes an index only from an author the intake gate trusts.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: R16 guarded closing lines only while fr also closes issues directly

R16 adds a refusal in the GitHub clients' edit_issue_state.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Epics without issues left R10, R11 and R19 undefined

R10 defines delivered without an issue; R19 uses it; R11 prints four facts instead of one ladder state.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The skill no longer filed the triage feature the brief asked for

R22 ends by adding or printing the Feature entry.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: R26 had no Test Plan line; create and render had no behaviour; smaller mismatches

R26 defines both verbs and check's slug; Test Plan lines added for R26 and R25; link_parent dropped from the shape.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: Too large for one plan; R21 went past the brief

Design H names four plans in order; R21 reduced to a warning.

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2026-11-29T01:24:51+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: R18 did not bound the cost of reading sub-issues

R18 requires reading children only for issues the list read marks as parents.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-29T01:25:04+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  epic-artifact-kind: developer
  epic-close-invariant: developer
  epic-decisions-journal: developer
  epic-forge-live: tester
  epic-issue-index: developer
  epic-spec-link: developer
  epic-sub-issues: developer
  epic-triage: developer
  epic-wayfinding-skill: developer
row_kinds:
  epic-artifact-kind: candidate
  epic-close-invariant: candidate
  epic-decisions-journal: candidate
  epic-forge-live: live
  epic-issue-index: candidate
  epic-spec-link: candidate
  epic-sub-issues: candidate
  epic-triage: candidate
  epic-wayfinding-skill: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-30-epics-kind-and-verbs-p1 created=2026-11-29T23:52:41+00:00 -->
### tier-2026-11-30-epics-kind-and-verbs-p1 · decision · tier: phase 1 adds a kind to the artifact framework and moves the journal kind to 5 with a migration every repo's journals take

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-epics-kind-and-verbs-p2 created=2026-11-29T23:52:44+00:00 -->
### phase-split-2026-11-30-epics-kind-and-verbs-p2 · decision · ask: phase 2 builds the epic engine and the fr epic verbs (R6-R11, R19, R26), an ask of its own on top of the kind and journal scope of phase 1
