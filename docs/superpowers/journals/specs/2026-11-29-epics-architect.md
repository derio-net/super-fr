<!-- fr:journal-schema=4 -->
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
