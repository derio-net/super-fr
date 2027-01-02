<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-roadmap-lifecycle

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-02T08:49:05+00:00 input=true -->
### brief · discovery · Batch roadmap-lifecycle: super-fr#2316 (S7) and super-fr#2317 (S8)

Batch title: Roadmap: lifecycle, dependencies and downstream impact. Two issues, one pull request.

super-fr#2316, Triage experience: S7 roadmap-lifecycle. Body: Show stage-specific progress from exploration through verification and completion. Expand workstreams without inflating initiative counts. Preserve stage while parked and distinguish merged from verified.

super-fr#2317, Triage experience: S8 roadmap-dependencies. Body: Inspect prerequisites, downstream impact and affected workstreams. Distinguish satisfied, blocking, unknown and proposed links, with evidence. Neither a common wave nor a suggestion proves a dependency.

Note: Coordinate the graph contract with #2322 before implementing the view. Keep S6 as the published chart prerequisite.

Why these belong together: Both views inspect the same workstreams after S6. Check fr epic child for both #2316 (S7) and #2317 (S8) before work; require both ready. Follow the published triage-experience chart, cite both child anchors and cover both in the spec, acceptance and browser walk. Retain stages through parking, separate merge and verification, avoid double counting, and distinguish proposed, blocking, satisfied and unknown links with evidence. Coordinate the dependency contract with #2322. Verify each issue independently in the same run and PR; include both closing references. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=discovery scope=spec id=intake created=2027-01-02T08:49:05+00:00 -->
### intake · discovery · Both children are ready, and the contract of super-fr#2322 is in the branch

`fr epic child` names #2316 as triage-experience#S7 and #2317 as triage-experience#S8; `fr epic check --ready` passed for both. The branch holds e5d672b899 (roadmap-priority) and 210a47660f (epic-relationships). `fr run start --issue` and a spec's `epic:` key each take one child, so the run and the front matter name S7 and the spec text cites S8.

<!-- fr:journal kind=decision scope=spec id=two-views created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### two-views · decision · A Priority / Lifecycle switch on Roadmap, Priority the default

Round 1 question 1. Not taken: stages on today's cards with no second view; grouping Roadmap by stage instead of rank.

<!-- fr:journal kind=decision scope=spec id=six-stages created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### six-stages · decision · Exploring, Planned, Building, In review, Merged, Verified

Round 1 question 2. Not taken: a Specified stage read from specs; a shorter four-stage ladder.

<!-- fr:journal kind=decision scope=spec id=main-stage created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### main-stage · decision · The main stage is the least advanced workstream under way

Round 1 question 3; with none under way, the earliest unfinished stage. Not taken: the most advanced stage; the least advanced of all.

<!-- fr:journal kind=decision scope=spec id=verified-proof created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### verified-proof · decision · Only a recorded pass of a post-merge gate proves work verified

Round 1 question 4. Other merged work stays Merged and says why. Not taken: counting a merged pull request with no gate as verified; counting a closed issue as verified.

<!-- fr:journal kind=decision scope=spec id=held-gate-open created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### held-gate-open · decision · A known held gate keeps an initiative out of Completed

Round 1 question 5. This changes the merged rule of 2027-01-batch-roadmap-priority. Verification that is not recorded does not hold it. Not taken: requiring recorded verification; leaving the rule as it is.

<!-- fr:journal kind=decision scope=spec id=chart-links-only created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### chart-links-only · decision · Dependencies come from chart links, with direct and indirect impact

Round 1 question 6. Suggestions stand apart. Not taken: direct links alone; also listing batch order.

<!-- fr:journal kind=decision scope=spec id=verification created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### verification · decision · Verified with the candidate strategy, nothing owed after the merge

Round 1 question 7: scenarios over the installed build and a browser walk of both views, gate developer. Not taken: a tester walk after the merge; a live strategy.

<!-- fr:journal kind=decision scope=spec id=closed-and-unknown created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### closed-and-unknown · decision · Closed and Unknown are shown beside the six stages

456 of 689 closed issues of the live scope have no merged pull request in the facts. Calling them Merged or Verified would claim what nothing shows, so they read Closed and say why.

<!-- fr:journal kind=decision scope=spec id=one-rule-for-links created=2027-01-02T08:49:05+00:00 decided_by=operator -->
### one-rule-for-links · decision · The page uses fr.epic.links in process, not its JSON

super-fr#2322 defined the contract with one engine behind the text and the JSON. Roadmap already holds the parsed charts, so it calls that engine and has the same states as `fr epic check --ready`. Where no chart was read, the links the published indexes disclose stand in.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2027-01-02T08:49:05+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Unread charts, labels, specs and issue states must read as unknown, never as satisfied, verified or absent

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-02T08:49:05+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Chart text and the names of unpublished charts reach new markup on a page

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2027-01-02T08:49:05+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · The skill and two guides explain what proves each stage and each link state

<!-- fr:journal kind=finding scope=spec id=s1 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The open-issue stage mapping leaves pr-ready, merged and an unread cursor without a stage

check: codebase
target: spec
evidence: spec §Design "Stages" ("with `in-progress` and `pr-draft` as Building, `blocked` and `backlog` as Planned, and a draft whose `CursorPosition.kind` is `deliver-done` as In review"); packages/fr/src/fr/triage/stage.py:18-31 (seven stages), stage.py:52-60 (an open issue can be `pr-ready` or `merged`); packages/fr/src/fr/triage/model.py:490,493 (`cursor`, `cursor_read` of `read`/`unread`/`no-clone`)
scope: the lifecycle.py mapping is new in this change
`Issue.stage` (model.py:621) can be `pr-ready` or `merged` for an open issue, but the Design maps neither. R1 and R2 say what they should be: In review, and Merged with the note "its issue is still open". The Design also says nothing about a batch draft whose cursor was not read (`cursor_read` `unread` or `no-clone`, so `cursor` is None). As written, that draft silently reads Building, although whether it delivered is not known. Fix: add `pr-ready` → In review and `merged` → Merged ("its issue is still open") to the mapping. Say what an unread cursor gives: Building with a note that delivery could not be read, or Unknown. Pin that case in roadmap-lifecycle.sh.

<!-- fr:journal kind=finding scope=spec id=s2 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The main-stage rule (R3) does not settle unknown workstreams beside known ones, or which Merged counts as under way

check: consistency
target: spec
evidence: spec R3 ("When only workstreams of unknown stage are left to decide it … it is Unknown"; "Merged with something still owed"); R2 lists five Merged reasons; decision main-stage
scope: the rule is defined by this spec
Take {In review, Unknown} or {Planned, Unknown}. The unknown workstream could be Building, which would change the least advanced stage. R3 does not say whether the known ones decide or the initiative is Unknown. R3 also does not say which of R2's five Merged reasons count as "something still owed". The gate owed and the pending live walk plainly do. "Its issue is still open" is open to either reading. "Nothing asked" and "not recorded" seem to count as finished, which matches R8. Fix: spell the rule out in full. For example: under way = Building, In review, and Merged because a gate is owed, the live walk is pending or the issue is open. Unknown whenever an unknown workstream could be less advanced than the stage the known ones give (or the alternative chosen). Add rows to roadmap-lifecycle.sh for the mixed cases.

<!-- fr:journal kind=finding scope=spec id=s3 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A sub-feature with no issue that an archived spec delivered reads Exploring, while its links call it satisfied

check: consistency
target: spec
evidence: spec R1 ("Exploring (a sub-feature with no issue)"; Closed only "in a chart recorded closed"); packages/fr/src/fr/epic/ready.py:34-42 (`delivered`: no issue → an archived spec naming it); packages/fr/src/fr/epic/links.py:222-239; spec §Verification ("a target delivered by an archived spec")
scope: the stage rule and the joined link ends are new here
The Design joins link ends to R1's workstreams and shows each end's stage. So a target that an archived spec delivered would show as "Exploring · satisfied". It would also count as not started in R3, which can make an initiative whose work is finished read as Exploring. Fix: R1 should say that a sub-feature with no issue that an archived spec delivers reads Closed, or another finished reading, and names the spec. It reads Unknown when the specs could not be read (links.UNREAD_SPECS). Exploring is only for sub-features nothing delivered. The specs are the same lazy read that R9 already needs.

<!-- fr:journal kind=finding scope=spec id=s4 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · view(charts, None, …) drops every closed chart's links and gives no groups

check: codebase
target: spec
evidence: spec §Design "Dependencies" ("`fr.epic.links.view(charts, None, issues)`"); packages/fr/src/fr/epic/links.py:540-552 (`slug` None keeps only links whose source is a live chart, `grouped = {}`); links.py:513-538 (`_groups`: overview, siblings, parts, prerequisites, within, dependents, related); spec R9, R14, "the page words no rule of its own"
scope: the choice of call is this change's
With `slug=None`, a card whose chart is closed shows nothing it waited on, and links from closed charts never appear as dependents. That breaks R9 ("a card lists …") for completed initiatives. It also yields no groups, so the page would need a grouping rule of its own for R14 (overview, siblings, related). Fix: call `view(charts, slug, issues)` once for each chart, closed charts included, through one shared `ReadOnce`. Take prerequisites, within, dependents, overview and related from `View.groups`.

<!-- fr:journal kind=finding scope=spec id=s5 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The index fallback cannot give R11's reason and decision, and its edge cases have no answer

check: codebase
target: spec
evidence: spec R11 ("its reason and the decision that confirmed it … or the published index"), R13; packages/fr/src/fr/triage/model.py:558-568 (`EpicLink`: id, kind, from, binding, epic, child, issue; no reason, no decision); packages/fr/src/fr/epic/index.py:70-79 (`payload` leaves `why` out); packages/fr/src/fr/triage/epics.py:76-87 (`_prerequisites` skips non-binding links and links whose `from` is None)
scope: the fallback is new in this change
The facts hold no reason or decision for an index link, so R11 cannot be met from an index. Reading the index "as `epics._prerequisites` reads them" also loses three things. Suggestions are dropped. A binding link from the whole chart (`from: None`) is skipped, so it is absent rather than unknown, which breaks R13. A disclosed target child with no issue yet (`epic` set, `issue` None) has no stated result. R13 says the fallback applies when "a repository's charts were not read", but the Design says "an epic whose chart was not read". Fix: R11 should say an index link shows what the index discloses (kind, prerequisite or suggestion, the target's issues) and that its reason is not in the facts. The Design should read suggestions and whole-chart links too, the latter as unknown, and give a no-issue target Unknown with why. Pick one scope for the fallback.

<!-- fr:journal kind=finding scope=spec id=s6 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The lazy spec read needs a change to Landed.charts and a failure path, and the Design shape names neither

check: codebase
target: spec
evidence: spec §Design ("`charts.read_charts` also gives the specs … read only when a target with no issue needs them; when they cannot be read, that target is unknown"); packages/fr/src/fr/epic/intake.py:121-131 (`Landed.charts(specs: list, unread)`, eager); packages/fr/src/fr/triage/charts.py:109 (`_named(found).charts([])`); packages/fr/src/fr/epic/speclink.py:165-167 (`landed_specs` raises `ViewUnreachable`); links.py:144-152,236-238
scope: this change adds the spec read
`Landed.charts` takes a ready list, so a lazy read needs a callable, either on `Landed.charts` or through `charts_from` directly. If `landed_specs` raises inside `Charts.spec_links` (a cached_property), the error leaves `view()` and the whole page fails. It does not make one target unknown. Fix: read the specs through a callable. On `ViewUnreachable`, return no links and one archived `UnreadSpec` carrying the cause, so `_prerequisite` answers Unknown through the path it already has. Add `epic/intake.py` to the Design shape if `Landed.charts` changes.

<!-- fr:journal kind=finding scope=spec id=s7 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The Design decides R8 in roadmap._progress but computes the gate evidence after it

check: consistency
target: spec
evidence: spec §Design ("`workstreams(found, facts, judgements)` takes the initiatives `roadmap.initiatives` built"; "`roadmap._progress` takes the held gates of its closed members, so R8 is decided in one place"); packages/fr/src/fr/triage/roadmap.py:297 (`_progress`), roadmap.py:401 (called inside `initiatives`)
scope: the split is this change's
`lifecycle.workstreams` runs on the output of `initiatives`, but `_progress` runs inside `initiatives`. So `_progress` cannot use the lifecycle's per-issue gate reading. It would have to gather an issue's merged PRs (linked ones plus `batch_pr` of each batch that lists it) a second way, and roadmap.py importing lifecycle.py would create an import cycle. Fix: name one pure function for an issue's merged-work evidence, e.g. in lifecycle.py with no import of roadmap, or in batch.py beside `pr_gate_labels`. Both `_progress` and `workstreams` call it.

<!-- fr:journal kind=finding scope=spec id=s8 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The filter bar across two views is not specified (attributes, stage meaning, group hiding, empty view)

check: consistency
target: spec
evidence: spec §Design "The page" ("Lifecycle rows … carry the card's `data-item`"); packages/fr/src/fr/triage/filters.py:423-428 (each `[data-item]` is filtered on its own attributes, and an id counts as shown when any of its elements matches); packages/fr/src/fr/triage/roadmap_render.py:103-110 (only `div.rank-group` is hidden), :113 (NONE_SHOWN); acceptance states `filtered-by-stage`, `lifecycle-nothing-matches`, `lifecycle-empty`
scope: R15 and the Lifecycle view are new here
Lifecycle rows need the card's whole `item_attrs` (`data-search` and every `data-f-*`), not only `data-item`. Otherwise an initiative counts as shown through a row in the hidden panel while its card is filtered out. The spec also does not say whether a stage filter matches the main stage or any workstream's stage. Lifecycle's stage groups are not `div.rank-group`, so the rank-group script does not hide them when empty, and no empty message is given for them. Nothing says what Lifecycle shows when every initiative is completed. Fix: state that rows carry the same `item_attrs` as the card, and define what the stage filter matches. Give stage groups the rank-group hiding and a NONE_SHOWN line, and define the empty Lifecycle message.

<!-- fr:journal kind=finding scope=spec id=s9 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The expand-all control cannot work with scripts off, as R16 requires

check: consistency
target: spec
evidence: spec R16 ("every expansion work[s] … with scripts off"), §Design ("the control that expands all opens those and stores nothing"); packages/fr/src/fr/triage/filters.py:8-11 (the bar is hidden until its script shows it, so no control that does nothing shows); packages/fr/src/fr/triage/components.py:9-12 (the tab row is hidden until the script runs)
scope: the control is new here
The button needs a script, so with scripts off it shows and does nothing. Fix: render it `hidden` and let a constant script reveal it, as the existing pages do. Say that with scripts off each `details` still opens on its own. Add a scripts-off check of this to the acceptance states.

<!-- fr:journal kind=finding scope=spec id=s10 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The existing triage-roadmap scenario refuses the word "verified" on Roadmap

check: codebase
target: spec
evidence: tests/scenarios/triage-roadmap.sh:195-196 (`refuse_grep '(^|[^a-z])(done|verified)([^a-z]|$)'` over the tag-stripped `<main>`, "closed, never done or verified"); spec R1/R2 (a Verified stage), R15 (the stage filter lists every value it knows, filters.py:103-130); acceptance amendment of triage-roadmap-completed-unknown
scope: this change makes the page say "verified"
The filter bar's value names and the breakdown ("1 verified") put the word into `<main>` text. The old assertion then fails, even though the spec amends that row. The Design shape lists only the two new scenarios. Fix: add `tests/scenarios/triage-roadmap.sh` to the Design shape. Replace the refusal with its new meaning: nothing reads Verified without a counted pass, and closed work with no merged pull request reads Closed.

<!-- fr:journal kind=finding scope=spec id=s11 created=2027-01-02T09:03:38+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · No check pins R17 for a chart named only as the other end of a link, or R16's same bytes over the new sections

check: consistency
target: spec
evidence: spec R17, §Design ("which the existing leak check of the `triage-roadmap` scenario pins"), §Verification (what roadmap-dependencies.sh holds); tests/scenarios/triage-roadmap.sh:218-231 (leak check), :235-237 (second render), and its fixture charts have no Relationships rows (grep for Relationships/needs/part-of/related: none)
scope: the link-end exposure is new here
The existing leak check cannot catch a chart that appears only as the far end of a link, because its fixture has no links. Its same-bytes check covers no stage or dependency markup either. Fix: in roadmap-dependencies.sh, link an unranked, unpublished chart to a published one. Run the same leak check over the state directory, the carried files and the published copy, and add a second render compared byte for byte. Name both in §Verification.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2027-01-02T09:03:38+00:00 -->
### spec-review-1 · review · independent spec review: 11 findings (s1-s11)

Decisions two-views, six-stages, main-stage, verified-proof, held-gate-open, chart-links-only, verification, closed-and-unknown and one-rule-for-links are honoured. No decision is contradicted or dropped. All of R1-R18 have an acceptance row. The Test Plan heading and its "Nothing to walk:" line are well-formed.
findings: s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, s11
verified:
- packages/fr/src/fr/triage/stage.py:18-31,52 — Stage, STAGES, derive_stage
- packages/fr/src/fr/triage/model.py:583,621 — Issue and its derived `stage`
- packages/fr/src/fr/triage/model.py:373,403,490,493 — CursorKind `deliver-done`, CursorPosition, PullRequest.cursor and cursor_read
- packages/fr/src/fr/triage/collect.py:1213-1220,1446 — cursor and gate labels are copied onto issue PRs too
- packages/fr/src/fr/triage/model.py:1077,1083,1087 — gated_prs, passed_prs, passed_cut
- packages/fr/src/fr/triage/model.py:133-153 — schema 27 (passes_counted, passed_cut), FACTS_SCHEMA 29; batch_drive.py:193 reads facts.schema_
- packages/fr/src/fr/triage/batch.py:358 — batch_pr
- packages/fr/src/fr/triage/batch.py:611-636 — dependency_labels; everything after batch_pr needs only the PR and the facts, so pr_gate_labels can be split out
- packages/fr/src/fr/labels.py:118,425,435,492 — FR_AWAITING_LIVE, held_gates, gate_held, passed_gates
- packages/fr/src/fr/triage/sets.py:20-21 — awaiting-live is an open issue
- packages/fr/src/fr/triage/roadmap.py:34,72,297,358 — Member (state, parked), Initiative (members, unissued, chart_closed, chart_read_at, listed_in_full, shares, issue), _progress, initiatives
- packages/fr/src/fr/epic/links.py:222,252,494,513,540 — _prerequisite, _state (returns state and cause), Shown, _groups, view
- packages/fr/src/fr/epic/ready.py:20,34 — IssueStates, delivered (the `--ready` rule)
- packages/fr/src/fr/triage/charts.py:38,115 — RepoCharts.committed_at, read_charts
- packages/fr/src/fr/epic/speclink.py:165 — landed_specs
- packages/fr/src/fr/triage/epics.py:76,365 — _prerequisites, batch_warnings (the issue-state reading to share)
- packages/fr/src/fr/triage/components.py:282-325 — TABS_SCRIPT: panels are not hidden with scripts off, and an anchor naming a panel selects its tab
- packages/fr/src/fr/triage/components.py:328-460 — FOLD_SCRIPT: data-remember, and an open set by a script stores nothing
- packages/fr/src/fr/triage/inspector.py:54-61 — the first part of the address is the anchor, so `#lifecycle` can select the panel
- packages/fr/src/fr/triage/filters.py:72,423-428 — item_attrs; the count takes each data-item once
- packages/fr/src/fr/triage/roadmap_render.py:103-113,423 — rank-group script, NONE_SHOWN, render_roadmap
- packages/fr/src/fr/commands/triage_cmd.py:1507,1570-1571 — write_overview, read_charts then initiatives
- tests/scenarios/triage-roadmap.sh:218-231 — the existing leak check
- docs/epics.md:208 — an overview, a shared wave or an imported decision is no prerequisite (matches R10)
- plugins/super-fr/skills/fr-triage/SKILL.md, .opencode/skills/fr-triage/SKILL.md, .hermes/skills/fr/fr-triage/SKILL.md, docs/explainers/fr-triage.md, docs/epics.md — exist (R18)

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2027-01-02T09:03:38+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · Mixed unknown stages, an unread cursor and a link-end leak each need a case that fails when the rule is wrong

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The open-issue stage mapping leaves pr-ready, merged and an unread cursor without a stage

Design maps every open-issue stage; an unread cursor is Building with a note (R1); the scenario holds both.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The main-stage rule (R3) does not settle unknown workstreams beside known ones, or which Merged counts as under way

R3 is now an ordered rule that names which Merged is under way and lets known workstreams decide beside unknown ones; the scenario holds the mixed cases.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A sub-feature with no issue that an archived spec delivered reads Exploring, while its links call it satisfied

R1: a sub-feature an archived spec delivered is Closed and names the spec, and Unknown when the specs cannot be read; both use fr.epic.ready.delivered.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: view(charts, None, …) drops every closed chart's links and gives no groups

Design calls view once per chart, closed ones included, over one ReadOnce, and takes its groups.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The index fallback cannot give R11's reason and decision, and its edge cases have no answer

R11 and R13 say what an index link can show and one scope for the fallback; the Design reads every row. One part does not occur: epic.index._link refuses a binding link with no From, so no binding whole-chart link reaches the facts. The same check showed that a Needs whose sub-feature has no issue is skipped today; the Design makes it unknown.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The lazy spec read needs a change to Landed.charts and a failure path, and the Design shape names neither

Landed.charts takes callables; a failed spec read gives one unread archived spec, so the target is unknown and the page is written. intake.py is in the Design shape.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The Design decides R8 in roadmap._progress but computes the gate evidence after it

merged_work is the one per-issue reading, in lifecycle.py with no run-time import of roadmap; initiatives hands owed gates to _progress.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The filter bar across two views is not specified (attributes, stage meaning, group hiding, empty view)

Rows carry the card's whole item_attrs; the stage filter matches the main stage; stage groups hide like rank groups; the empty views are defined.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The expand-all control cannot work with scripts off, as R16 requires

The control is rendered hidden and shown by its script; R16 says each initiative expands on its own with scripts off.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The existing triage-roadmap scenario refuses the word "verified" on Roadmap

triage-roadmap.sh is in the Design shape with the assertion that replaces the refusal.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2027-01-02T09:03:38+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: No check pins R17 for a chart named only as the other end of a link, or R16's same bytes over the new sections

The dependency scenario links a published chart to an unpublished one and runs the leak check; both new scenarios compare a second render.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2027-01-02T09:04:34+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  roadmap-counts-once: developer
  roadmap-dependency-states: developer
  roadmap-downstream-impact: developer
  roadmap-lifecycle-docs: none
  roadmap-lifecycle-stages: developer
  roadmap-merged-not-verified: developer
  roadmap-stage-dependency-filter: developer
row_kinds:
  roadmap-counts-once: candidate
  roadmap-dependency-states: candidate
  roadmap-downstream-impact: candidate
  roadmap-lifecycle-docs: none
  roadmap-lifecycle-stages: candidate
  roadmap-merged-not-verified: candidate
  roadmap-stage-dependency-filter: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2027-01-batch-roadmap-lifecycle--roadmap-lifecycle-p2 created=2027-01-02T09:07:59+00:00 -->
### phase-split-2027-01-batch-roadmap-lifecycle--roadmap-lifecycle-p2 · decision · ask: dependencies and downstream impact are super-fr#2317, an issue of its own that the brief asks to verify independently

<!-- fr:journal kind=decision scope=spec id=phase-split-2027-01-batch-roadmap-lifecycle--roadmap-lifecycle-p3 created=2027-01-02T14:11:37+00:00 -->
### phase-split-2027-01-batch-roadmap-lifecycle--roadmap-lifecycle-p3 · decision · review-size: the drawing and its view are reviewed apart from the link rules they draw

<!-- fr:journal kind=decision scope=spec id=dependencies-graph-view created=2027-01-02T14:18:36+00:00 -->
### dependencies-graph-view · decision · Build the Dependencies view with its graph, as the recovered mockup 24.svg shows; it extends two-views to three

Answered in this session's form on 2027-01-02, after the epic's mockups were recovered: the spec had listed a graph as a non-goal without having seen them. Answer: a Dependencies view with the graph. Not taken: the view without a drawing; no third view. The wave orchestrator said that it did not submit this answer, so it was given by whoever holds the session's tab, taken to be the operator. This entry does not carry answered_by=operator: fr accepts that mark only for an answer given after the open unit was issued (14:11Z), and the answer came before. chart-links-only stays: the card keeps its dependency section.

<!-- fr:journal kind=discovery scope=spec id=amendment-review created=2027-01-02T14:18:55+00:00 -->
### amendment-review · discovery · Independent review of the amendment: 14 findings, d1 to d14, all corrected in the spec, the plan or the rows

RoadmapSpecDelta (fr-spec-reviewer) reviewed cf5538c7f0 against the decisions, the mockup and the code. Corrected: the decision is recorded (d1); columns in two passes, suggestions never move a confirmed column (d2); a cycle is between workstreams only, never claimed for initiatives that need different work of each other (d3); unknown ends have a node and are no absence (d4); the bottleneck count is per workstream, defined, and checked against hand-written numbers (d5); the list beside a drawing is never filtered (d6); a node's figures count other initiatives' workstreams (d7); node targets (d8); nodes are HTML links over an aria-hidden SVG (d9); lanes and the order in a column (d10); who owns an end (d11); three-view wording, rows and states (d12); an id for each link row on the card (d13); the arrow direction in the legend and the mockup parts left out by name (d14).
