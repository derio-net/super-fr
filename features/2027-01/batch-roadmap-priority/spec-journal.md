<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-roadmap-priority

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-01T21:27:31+00:00 input=true -->
### brief · discovery · Issue super-fr#2315: Triage experience S6 roadmap-priority

Title: Triage experience: S6 roadmap-priority

Body: Give Roadmap its own tab. Reconcile charts, features and tracked epics without duplication. Explain rank, ties, rationale, parking and assessment age separately from collection. Hide completed work by default, not unknown work.

Batch text: S6: reconcile charts, features and tracked epics in one Roadmap, including rank, rationale, ties and assessment age. Deliver #2315 as the published triage-experience child S6 of #2309. Use epic child intake and the published decisions; build on the shared shell and earlier children. Reconcile tracked epics, features and charts once, distinguishing assessment age, ties and parking from progress and unknowns. Verify in a browser with realistic data and preserve existing links. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=discovery scope=spec id=boundaries created=2027-01-01T21:27:31+00:00 -->
### boundaries · discovery · What the epic leaves to later children

S7 owns stage-specific progress, expanded workstreams and merged versus verified; S8 prerequisites, downstream impact and the relationships between charts; S5 Follow. S6 builds the page, the one card per initiative and the explanation of its priority.

<!-- fr:journal kind=decision scope=spec id=chart-field created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### chart-field · decision · A ranked entry can name a chart before it has an issue

Operator, round 1 question 1: a `chart:` key on ranked entries, judgements schema 23; the card stays the same after the chart is published (epic:triage-experience#D1). Not taken: charts without an issue stay unranked until published.

<!-- fr:journal kind=decision scope=spec id=assessed-at created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### assessed-at · decision · Each ranked entry can carry its own assessment date

Operator, round 1 question 2: an optional `assessed_at` set by the triage agent; without one the card says so and names the ranking's date. Not taken: the whole ranking's date on every card.

<!-- fr:journal kind=decision scope=spec id=parking-rule created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### parking-rule · decision · Parked by an explicit reason, or because every open issue is judged parked

Operator, round 1 question 3. The epic parent's own judgement never counts: it says "tracking only" today. Not taken: the explicit key alone; derivation alone.

<!-- fr:journal kind=decision scope=spec id=overlap-two-cards created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### overlap-two-cards · decision · A group and an epic that share issues keep two cards that name the overlap

Operator, round 1 question 4. A group that names exactly the epic's own issue is the same card. Not taken: nesting a wholly contained group inside the epic's card.

<!-- fr:journal kind=decision scope=spec id=verification created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### verification · decision · Verified with the candidate strategy, nothing owed after the merge

Operator, round 1 question 5: a scenario over the installed build and a browser over realistic data, wide and phone, light and dark, scripts off. Not taken: a tester walk on the live scope after the merge.

<!-- fr:journal kind=decision scope=spec id=parked-not-next created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### parked-not-next · decision · A parked initiative leaves Next up

Parked means deliberately not now, and Next up answers what to start. Both read the same rule, so the two pages cannot disagree. The cards, counts and ranks stay on Roadmap.

<!-- fr:journal kind=decision scope=spec id=ties-by-title created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### ties-by-title · decision · A tie stays in title order and the page says so

The order of entries in the file is not a stated priority, and the epic excludes ranking by the renderer.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-01T21:27:31+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Chart text and unpublished chart names reach a page, and the privacy guard learns a new key

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2027-01-01T21:27:31+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Unread charts, clones and child lists must read as unknown, never as absent or completed

<!-- fr:journal kind=finding scope=spec id=s1 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The facts cannot show that a group's issue is closed, so no group can ever count closed or be completed

check: codebase
target: spec
evidence: R11, R12 (group rule), R13, Background "32 of 69"; Design "A group's id that is not in the facts is unknown"; collect.py:935 and :1025 list open issues only; collect.py:1772-1796 adds only closed issues labelled fr:in-progress/fr:claimed; epics.py:55-63 `Members.counts` says "no inference from a missing manual issue"
scope: the spec's own completion rule cannot be met for groups with the facts it is allowed to read (the collector is a non-goal)
A closed issue is not in the facts at all, so under the Design every closed member of a group is "unknown". No group is then ever completed, its closed count is always 0, and the 32 all-closed entries stay in the open sections as unknown. Fix it one of two ways. Either define "known closed" for a group member (its repo is in `facts.collected`, the repo has no `issues` truncation warning, and the issue is absent from the open list; the card says "not open"), or lift the non-goal so that collect reads the members of ranked groups, as it already reads ranked epic parents (collect_epics.py:233-241).

<!-- fr:journal kind=finding scope=spec id=s2 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · An epic ranked through `chart:` is no longer read once it closes, unlike the same epic ranked through `epic:`

check: codebase
target: spec
evidence: triage_cmd.py:721 passes only `f.epic` as `ranked_epics`; collect_epics.py:231-241 makes only those ranked parents candidates "even if all its children are closed"; R3 "Publishing the chart ... changes neither the entry nor the link"; R12 epic rule
scope: this change adds the key, and without this it gives `chart:` entries worse evidence than `epic:` entries
A published epic that closes drops out of the listed open issues, so its `NativeParent` is never read. Its card turns unknown (or loses its index) where an `epic:` entry would become completed. Fix: resolve each `chart` entry to its issue (through the previous facts' index slug, or the chart's `issue`) and add it to `ranked_epics`. Add triage_cmd.py:721 to the Design and the Design shape, and reword the non-goal so that it excludes collector logic but allows this input.

<!-- fr:journal kind=finding scope=spec id=s3 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The Design resolves a chart to an issue by two different rules, and the two can disagree

check: consistency
target: spec
evidence: Design §Initiatives "unless a chart that was read names another issue: then the chart file decides, and the index stays an epic of its own" vs "`EpicRelationships.members` and `checks` learn `chart`: it resolves through the slug of a trusted index" (epics.py:116-132, :134-156)
scope: this is the new join itself
Take a chart S whose file names issue X while the index on issue Y also carries slug S. The `chart: repo:S` card joins X, but `members()`, `fr triage check` and Next up resolve the same entry to Y. Both cards then know slug S, so their `initiative-<repo>-S` anchors collide and "made unique" suffixes them, which breaks the stable link R3 promises. Fix: give `initiatives()` and `EpicRelationships` one shared resolver. When a read chart and an index disagree, make the entry's members unknown and have the card say so. Anchor the index-only card by its number.

<!-- fr:journal kind=finding scope=spec id=s4 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Three joins are not defined — a group naming a chart's issue, one slug in two indexes, two charts naming one issue

check: consistency
target: spec
evidence: R2 defines a tracked epic only as a trusted index or the issue an entry names as `epic`; Design joins "a group's only id when that issue is a tracked epic"; facts.epics is keyed by issue (model.py:1112) and collect_epics.py:214 does not check slugs for uniqueness
scope: these gaps in R2's join can produce duplicate cards, which is what S6 exists to prevent
(a) A chart that was read and names issue N, with no trusted index and no `epic:` entry, is not a "tracked epic". A group whose only id is N therefore gets a second card. (b) Two trusted indexes in one repo with the same slug make `chart:` resolution ambiguous. (c) Two chart files naming one issue would merge. Fix: join a single-id group against any issue identity of an initiative. Make an ambiguous slug or issue join nothing, as `_identity` does for repo names (epics.py:105-114), and have the card say why.

<!-- fr:journal kind=finding scope=spec id=s5 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R12's chart rule allows "completed" with unknown evidence and conflicts with the epic rule for an epic that is also a chart

check: consistency
target: spec
evidence: R12 chart rule "nothing of it is known open"; R12 epic rule "no child is open or unknown ... its chart, if read, has no sub-feature without an issue"; lens-errors-1; R13; EpicSubFeature.issue is `str | None` (model.py:550-553)
scope: this defines completion for the new page
(a) A chart whose sub-feature issues are unknown is completed under the chart rule. That contradicts lens-errors-1 and R13. (b) An initiative that is both an epic and a chart falls under both rules. If the issue is closed, the list is unread and the chart is recorded closed, the chart rule says completed and the epic rule says not. (c) The epic rule checks sub-features without an issue only in a chart it read, yet the index lists them too. Fix: write one rule. An initiative is completed only when every source read says closed, none is unknown ("nothing of it is open or unknown"), and neither the chart nor the index lists a sub-feature without an issue.

<!-- fr:journal kind=finding scope=spec id=s6 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · R10 does not say how parking works when several entries rank one initiative, or whether sub-features with no issue block derived parking

check: consistency
target: spec
evidence: R10 "when its ranked entry carries parked"; R5 several entries per initiative; R11 counts sub-features with no issue
scope: this is the new parking rule, which also drives Next up (decision parked-not-next)
With two entries where only one carries `parked`, the initiative's parking and whether Next up shows it are undefined. A chart whose open issues are all judged parked but which still lists sub-features with no issue is also undefined. Fix: state both. For example, parked by reason when any entry is parked, with each entry's reason shown, and sub-features with no issue prevent derived parking.

<!-- fr:journal kind=finding scope=spec id=s7 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Next up gets no charts, so its anchors and its parking can differ from Roadmap's

check: codebase
target: spec
evidence: views.py:878 `next_up(facts, judgements, ...)` called by render.py:835 `_next_section`; Design "`initiatives(facts, judgements, charts)`", "next_up leaves out a parked initiative through the same roadmap function, and its rows carry the card's anchor"; the anchor uses the slug "when a slug is known" and is "made unique in order of rank and title"
scope: R17's Next up link and decision parked-not-next depend on it
The slug, the uniqueness suffixes (unranked charts count too) and derived parking for a chart with no issue all depend on the charts, and the Overview path has none. Next up can then link to an anchor Roadmap does not have, or offer an initiative Roadmap shows as parked. Fix: have write_overview read the charts once and pass them through `render_overview` and `_next_section` to `next_up`. Say so in the Design, and add the signature change to the shape.

<!-- fr:journal kind=finding scope=spec id=s8 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The new chart reader duplicates `fr.epic.intake.landed`/`fr.epic.links.Charts` and misses `repo` placement

check: codebase
target: spec
evidence: intake.py:92 `landed_view(root, fetch=False)`, intake.py:134-163 `landed` (archived charts under `repo`, closed set from root.py:549 `closed`), links.py:131 `Charts`, links.py:185 `charts_from`, links.py:59 `parse_text` (UTF-8 check before `parse_epic`); view.py:612-615 `epic_closed()` is empty under `repo`
scope: this is the design of the new module; reusing the helper is the repo's existing convention
`view.epics()` with `epic_closed()` never reports a closed chart under `repo`, where a closed chart is an archived file. An entry naming one then reads "not there" (R18) instead of completed. Calling `parse_epic` directly also skips the UTF-8 refusal. A second `Charts` type beside `fr.epic.links.Charts` is a second convention. Fix: build `read_charts` on `landed_view(..., fetch=False)` + `landed` + `Landed.charts`, memoised per (clone, tip). In R12 and R18, say what `repo` placement reads ("default ref", "archived means closed").

<!-- fr:journal kind=finding scope=spec id=s9 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R8's "age in days" has nothing to show with scripts off, though R16 says the page is complete without scripts

check: consistency
target: spec
evidence: shell.py:159-195 AGE_SCRIPT fills `.age` at runtime; R8 "shows it with its age in days"; R16 "With scripts off the page is complete"; acceptance state `scripts-off-dates`
scope: the new card's dates
With scripts off the card shows the bare date and no age, so a test cannot check R8 and R16 together. Fix: say that with scripts off the card shows the date alone, as the masthead does, or give the age as of the render time (and check the second-render byte equality with the same `now`).

<!-- fr:journal kind=finding scope=spec id=s10 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The "chart branch" masthead source is undefined when the scope has several repos

check: consistency
target: spec
evidence: R9; shell.py `Source(name, at)` holds one time; render.py:1468-1470 existing sources; `Charts` holds a commit date per repo
scope: this is a new masthead source
Each repo's placement branch has its own commit date, and some repos may not have been read. Fix: name the date shown (for example the oldest chart-branch commit read, with "not read for <n> repos"), or one source per repo.

<!-- fr:journal kind=finding scope=spec id=s11 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R14's "part of" has no named source, and the chart `part-of` rows belong to S8

check: decisions
target: spec
evidence: R14 "An epic that is a child of another says which one it is part of"; epic.md:56 S8 owns relationships between charts; links.py:79-85 `Chart.overview` reads `part-of` rows
scope: a possible pull-in of S8 scope
Fix: say that "part of" comes only from native parent evidence (`Facts.native_parents`, model.py:1114) and that chart relationship rows are left to S8.

<!-- fr:journal kind=finding scope=spec id=s12 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · fr triage check still reports an epic ranked by a single-id group as unranked, while Roadmap shows it ranked

check: consistency
target: spec
evidence: epics.py:135 `checks` counts only `f.epic` as ranked; R2 "a group whose only id is the epic's issue ... same initiative"; R20 adds only `chart`
scope: unsure — the check behaviour predates this change, but R2's join makes the two disagree; tagged in scope per the rule
Fix: make R20 and `checks` count a single-id group naming the epic as ranked, or have Roadmap say that check disagrees.

<!-- fr:journal kind=finding scope=spec id=s13 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · R15's source filter is single-valued, but a joined initiative is both an epic and a chart

check: consistency
target: spec
evidence: R15 "source (epic, chart, group)"; R2 joins an index and a chart file into one initiative
scope: the new filter
Fix: make the source filter multi-valued, so a joined initiative matches both `epic` and `chart`, and say so in R15.

<!-- fr:journal kind=finding scope=spec id=s14 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · R4's "a file fr shares" is undefined, so the no-leak claim cannot be tested as written

check: consistency
target: spec
evidence: R4; Verification "the unpublished chart is in no other file fr wrote"; state_ref.py:55-78 REF_FILES; privacy.py:442 `carried_files`
scope: a security-relevant requirement of this change (lens-security-1)
Fix: name the set: the other pages, snapshots, the REF_FILES walk that a state push carries, and exports. Have the scenario check exactly that set.

<!-- fr:journal kind=finding scope=spec id=s15 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The Design shape leaves out the skill mirrors R21 names, and the collect input s2 needs

check: consistency
target: spec
evidence: R21 "The fr-triage skill and its mirrors"; the mirrors exist at .opencode/skills/fr-triage/SKILL.md and .hermes/skills/fr/fr-triage/SKILL.md; the shape lists only plugins/super-fr/skills/fr-triage/SKILL.md
scope: the shape must draw what the Design says
Fix: add both mirror paths to the shape, plus triage_cmd.py:721 once s2 is fixed.

<!-- fr:journal kind=finding scope=spec id=s16 created=2027-01-01T21:41:29+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · Some acceptance rows leave parts of their linked requirements untested

check: consistency
target: spec
evidence: acceptance.yaml rows triage-ranking-names-chart (origin R20), triage-roadmap-one-card (origin R4), triage-roadmap-filter-links (origin R17); state `roadmap-empty`
scope: rows this change creates
triage-ranking-names-chart says nothing about `fr triage check` counting a chart-ranked epic (R20). triage-roadmap-one-card omits R4's "writes nothing / never named elsewhere". triage-roadmap-filter-links omits R17's manifest note. The `roadmap-empty` visual state has no requirement saying what an empty Roadmap shows. Fix: extend those three acceptance texts, and either add an empty-state line to R1 or drop the state.

<!-- fr:journal kind=review scope=spec id=spec-review created=2027-01-01T21:41:29+00:00 -->
### spec-review · review · independent spec review: 16 findings

acceptance rows:
- triage-roadmap-one-card (R1-R5, R14): covers everything except R4's no-write/no-leak; `roadmap-empty` has no requirement (s16)
- triage-roadmap-rank (R6, R7): covers
- triage-roadmap-assessment-age (R8, R9): covers, once s9 and s10 define scripts-off ages and the multi-repo date
- triage-roadmap-parked (R10): covers, once s6 is settled
- triage-roadmap-completed-unknown (R11-R13, R18): covers as written, but the completion rules need s1, s2, s5 and s8
- triage-roadmap-filter-links (R15-R17): covers everything except R17's manifest note (s16)
- triage-ranking-names-chart (R19, R20): R20 missing (s16)
- triage-roadmap-docs (R21): covers; verify none matches Verification
epic: no S7 (stages, merged vs verified) or S5 pulled in; the S8 risk is only R14's "part of" source (s11); S6's tab, reconciliation, rank/ties/rationale/parking/age, and hiding completed but not unknown work are all present. Decisions chart-field, assessed-at, parking-rule, overlap-two-cards, verification, parked-not-next and ties-by-title are all honoured.
verified:
- fr/epics/triage-experience/epic.md:40,41,44,54-56 — D1, D2, D5, S6, S7, S8 as cited
- packages/fr/src/fr/triage/epics.py:105-114 — `_identity` returns None for an ambiguous repo basename
- packages/fr/src/fr/triage/epics.py:116-132 — `members`: ids for groups, native list for epics, None when unread or partial
- packages/fr/src/fr/triage/epics.py:32-40 — `Members.awaiting_design`
- packages/fr/src/fr/triage/epics.py:134-156 — `checks`, `open_epics_without_feature`
- packages/fr/src/fr/triage/model.py:188-189 — JUDGEMENTS_SCHEMA is 22, so 23 is next
- packages/fr/src/fr/triage/model.py:1313-1346 — `Feature` (rank, title, ids, epic, why, start), `_one_membership_source`, serializer
- packages/fr/src/fr/triage/model.py:2464 — `Judgements.ranked_at` is a date
- packages/fr/src/fr/triage/model.py:2574 — stamp-refusal pattern (`_epic_features_need_schema_18`)
- packages/fr/src/fr/triage/model.py:538-575 — NativeParent (complete, children states), EpicSubFeature.issue optional, EpicIndex.slug
- packages/fr/src/fr/triage/model.py:1112 — `Facts.epics` keyed by issue
- packages/fr/src/fr/triage/model.py:1281 — `Judgement.detail` (R10's "recorded detail")
- packages/fr/src/fr/artifacts/view.py:602-615 — `ArtifactView.epics`, `epic_closed` (empty under repo)
- packages/fr/src/fr/placement/view.py:500-504 — quiet/stealth `epics`/`epic_closed`
- packages/fr/src/fr/artifacts/view.py:453 — `tip()` (memo key)
- packages/fr/src/fr/artifacts/view.py:739 — `view_for`
- packages/fr/src/fr/epic/model.py:244 — `parse_epic`; Epic.issue/title/sub_features at :114-117
- packages/fr/src/fr/commands/triage_kanban_cmd.py:510-525 — `board_final_envs` finds the clone through `Checkout.at(None).origin_repo()`
- packages/fr/src/fr/triage/shell.py:159 — AGE_SCRIPT selects only `.sources time[datetime]`
- packages/fr/src/fr/triage/render.py:304-315 — ISSUES_GENERATED holds `features`; OVERVIEW_MOVED/ISSUES_MOVED are derived with `dict.fromkeys`
- packages/fr/src/fr/triage/render.py:949-979 — `_features_table`, fold id `ranked-features`, (rank, title) order
- packages/fr/src/fr/triage/render.py:1468-1470 — masthead sources forge facts / ranking / rendered
- packages/fr/src/fr/triage/fragments.py:339-346 — `moved_notes` names the page by registry title
- packages/fr/src/fr/triage/components.py:81 — PAGES; :681 `fold(items=...)` is a data-rev hash only
- packages/fr/src/fr/triage/filters.py:56,101 — built-in `View`, `filter_bar`
- packages/fr/src/fr/triage/views.py:878-975 — `next_up` iterates features and skips non-actionable ones
- packages/fr/src/fr/commands/triage_cmd.py:1453-1532 — `write_overview` writes overview+issues, `checkouts` param, `pages_present`, `refresh_navs`
- packages/fr/src/fr/triage/wave_driver_execute.py:634-647 — driver page write passes `checkouts=self.checkout_paths`
- packages/fr/src/fr/triage/privacy.py:277-292 — `state_keys` includes `f.epic`; :304 `guard_state`
- packages/fr/src/fr/triage/state_ref.py:55-78 — REF_FILES carries no .html pages
- plugins/super-fr/skills/fr-triage/SKILL.md, docs/explainers/fr-triage.md (covers packages/fr/src/fr/triage/**), docs/epics.md — exist
- spec headings: `## Test Plan` is exact; no rollout or after-merge section

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2027-01-01T21:41:29+00:00 state=refuted resolves=s1 -->
### s1-resolved · finding [refuted] · resolves s1: The facts cannot show that a group's issue is closed, so no group can ever count closed or be completed

The facts do hold closed issues: collect views each judged key that is not open (triage_cmd.collect_into passes every judged key as `judged`; collect.py:1057 _judged_elsewhere; earlier closed ones are carried). The live scope's facts hold 687 closed issues, and every issue of the 31 all-closed groups is among them as closed. Only an id nobody judged is unknown, which is the intended reading. The Background now states this, so the rule's evidence is visible.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: An epic ranked through `chart:` is no longer read once it closes, unlike the same epic ranked through `epic:`

R20 and the Design: collect_into resolves a `chart` entry through the previous facts' indexes and adds its issue to the ranked epics; the non-goal now names that exception.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The Design resolves a chart to an issue by two different rules, and the two can disagree

One resolver in epics.py for Roadmap, members() and checks(); when a chart that was read and an index disagree nothing is joined through the slug, the entry has unknown members and the index-only card is known by its number.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Three joins are not defined — a group naming a chart's issue, one slug in two indexes, two charts naming one issue

R2: a group's only id joins any issue identity another source gives; an ambiguous repo name, slug or issue joins nothing and the cards say why.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R12's chart rule allows "completed" with unknown evidence and conflicts with the epic rule for an epic that is also a chart

R12 is one rule for every source: nothing open or unknown, and no sub-feature of the index or the chart without an issue unless the chart is recorded closed (fr closes a chart only when all of it is delivered).

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: R10 does not say how parking works when several entries rank one initiative, or whether sub-features with no issue block derived parking

R10: one entry with a reason is enough and each reason is shown with its entry; a sub-feature without an issue prevents derived parking.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Next up gets no charts, so its anchors and its parking can differ from Roadmap's

Design: write_overview reads the charts and builds the initiatives once and hands them to Roadmap and, through render_overview, to next_up.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The new chart reader duplicates `fr.epic.intake.landed`/`fr.epic.links.Charts` and misses `repo` placement

The reader is built on fr.epic.intake.landed_view(fetch=False), landed and Landed.charts, kept per (clone, tip), with no second chart type; R18 says what the repo placement reads and that archived means closed.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R8's "age in days" has nothing to show with scripts off, though R16 says the page is complete without scripts

R8: the age is filled by the browser as in the masthead; with scripts off the date stands alone.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The "chart branch" masthead source is undefined when the scope has several repos

R9: one `chart branch (<repo name>)` date per repo whose charts were read when the scope has several repos.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R14's "part of" has no named source, and the chart `part-of` rows belong to S8

R14: "part of" comes from the forge's parent and child links; what charts say of each other is S8's.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: fr triage check still reports an epic ranked by a single-id group as unranked, while Roadmap shows it ranked

R20: check counts an epic as ranked when an entry names it by issue, by chart or as a group's only id.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: R15's source filter is single-valued, but a joined initiative is both an epic and a chart

R15: an initiative that is both an epic and a chart matches either value.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: R4's "a file fr shares" is undefined, so the no-leak claim cannot be tested as written

R4 names the set (other pages, snapshots, the state branch's and an export's files, the published Batches copy) and the scenario checks it.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The Design shape leaves out the skill mirrors R21 names, and the collect input s2 needs

The shape names both mirrors and collect_into.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2027-01-01T21:41:29+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: Some acceptance rows leave parts of their linked requirements untested

R1 says what an empty Roadmap shows; the three acceptance rows are reworded in this record.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2027-01-01T21:42:54+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  triage-ranking-names-chart: none
  triage-roadmap-assessment-age: none
  triage-roadmap-completed-unknown: none
  triage-roadmap-docs: none
  triage-roadmap-filter-links: none
  triage-roadmap-one-card: none
  triage-roadmap-parked: none
  triage-roadmap-rank: none
row_kinds:
  triage-ranking-names-chart: candidate
  triage-roadmap-assessment-age: candidate
  triage-roadmap-completed-unknown: candidate
  triage-roadmap-docs: none
  triage-roadmap-filter-links: candidate
  triage-roadmap-one-card: candidate
  triage-roadmap-parked: candidate
  triage-roadmap-rank: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2027-01-batch-roadmap-priority--roadmap-priority-p2 created=2027-01-01T21:49:18+00:00 -->
### phase-split-2027-01-batch-roadmap-priority--roadmap-priority-p2 · decision · review-size: the join of entries, epics and charts with its completion and parking rules is reviewed before the page that shows it

<!-- fr:journal kind=decision scope=spec id=plan-review-interrupted created=2027-01-01T22:02:02+00:00 decided_by=operator -->
### plan-review-interrupted · decision · The interrupted plan-review step was put back to pending by reverting its one commit

The driver's own shell timeout killed fr during the chained plan-review step; fr holds such a run and has no command to release it. Inspected: the step runs fr plan self-review, which writes nothing, and the only change was commit 68dbcb605b (the step marked running in run.yaml). The operator chose: revert that commit and let fr run the step again. Reverted in 3e536a8445.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2027-01-02T04:19:11+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the page is a file a command writes, and the candidate walk and the browser evidence exercise it before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
