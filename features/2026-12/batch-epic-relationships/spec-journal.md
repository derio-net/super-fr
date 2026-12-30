<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-epic-relationships

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-29T22:49:46+00:00 input=true -->
### brief · discovery · Batch epic-relationships, issues 2322 and 2325

Batch `epic-relationships` of derio-net/super-fr: 2 issues, delivered as ONE pull request.

Batch title: Epic discovery: initiative links and optional parent-only publication

super-fr#2322. Epics: preserve cross-epic relationships and the initiative overview across sessions
Make the initiative overview and cross-epic dependencies discoverable from a child in a fresh session. Distinguish membership, related work and prerequisites.
Note: First priority after wave 39 alongside #2310. Agree the relationship contract with #2317; keep independent local views eligible. Check partial dependencies, unknowns, cycles and private charts.

super-fr#2325. fr-wayfinding: offer parent-only publication before an epic is split into children
fr-wayfinding explains how to publish a chart but does not offer a tracking parent when a validated chart has no children. Publication must stay optional, separate from rank and readiness, and unavailable under stealth.
Note: Open wave 40 alongside #2310, #2322 and #2307. Coordinate the publication section of fr-wayfinding with #2322. Verify decline, explicit approval, collection and later reuse of the same parent without publishing unintended children.

Why these belong together: One coherent wayfinding and discovery flow for #2322 and #2325. Preserve cross-epic relationships and the initiative overview from a child, distinguish membership, related work and prerequisites, and verify partial dependencies, unknowns, cycles and private charts. Coordinate with #2317 on the contract, not its UI. Offer parent-only publication for validated charts with no children or parent; cover decline, explicit consent, collection, reuse and stealth. Publication never implies rank or readiness. Keep #2307 separate. Verify each issue independently in the same run and PR; include both closing references. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=decision scope=spec id=q1-binding created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q1-binding · decision · A needs row binds when it names a decision of its chart

Question 1. Operator chose the recommended option: a row with no decision is a suggestion, shown and never blocking.

<!-- fr:journal kind=decision scope=spec id=q2-child-to-child created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q2-child-to-child · decision · A binding prerequisite is child to child

Question 2. A link to or from a whole epic is only a suggestion.

<!-- fr:journal kind=decision scope=spec id=q3-one-overview created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q3-one-overview · decision · At most one overview per chart

Question 3. Siblings are derived; nothing is written in the overview chart.

<!-- fr:journal kind=decision scope=spec id=q4-published-only created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q4-published-only · decision · The public index names only charts with a published parent

Question 4. Links to unpublished charts are counted, with no name and no reason.

<!-- fr:journal kind=decision scope=spec id=q5-index-line created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q5-index-line · decision · The contract is the local JSON and also the index's machine line

Question 5. The operator chose to add cross-epic needs to the hidden data line too, over the recommendation of local JSON alone. Accepted cost: an older fr reads those indexes as invalid. fr writes the new key only for charts that have relationships, so other indexes keep their bytes.

<!-- fr:journal kind=decision scope=spec id=q6-remember-decline created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q6-remember-decline · decision · A declined parent is remembered

Question 6. Recorded as a journal discovery; offered again only when the operator asks or the chart gains children.

<!-- fr:journal kind=decision scope=spec id=q7-real-charts-later created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q7-real-charts-later · decision · The real fr-operations charts are edited in a later session

Question 7. This run changes no real chart.

<!-- fr:journal kind=decision scope=spec id=q8-candidate created=2026-12-29T22:49:46+00:00 decided_by=operator -->
### q8-candidate · decision · Verified by the candidate strategy, no post-merge gate

Question 8.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-29T22:49:46+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The published index must not disclose unpublished charts

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-29T22:49:46+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · The skill and the epic guide are half of the deliverable

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The epic 1 -> 2 bump does not stop an older fr from calling a held child ready

check: codebase
target: spec
evidence: spec §The chart ("An older fr skips a section it does not know… The `epic` kind therefore goes from 1 to 2"); intake.py:120-125 and :113-114 parse landed text with no stamp check; artifacts/view.py:602-610 and placement/view.py:500-501 return raw epic text, never through `_as_current` (view.py:119-139, the only NewerStamp raise for reads); structure.py:834-836 skips unknown sections; check.py:149-152 runs validate_epic, never validate_artifact; runner.py:477-481 together with registry.py:1243-1245 mean an older gate never looks at the shared epic root under quiet.
scope: The bump is this change's chosen safeguard, and the spec states a protection it does not give.
An older fr's `fr run start --issue`, `fr epic child` and `fr epic check --ready` read a stamp-2 chart as raw text, skip `## Relationships`, and call the held child ready. Only `fr validate artifacts` (validate.py:211-223) ever sees the newer stamp. The spec should state the real limit: the bump only fails validation, and released fr versions still release held children. It should then decide whether that cost is accepted or mitigated (for example by keeping binding rows out of the shared root until every reader is upgraded). The justification as written should not stand.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · create and save will put stamp-2 charts on the shared fr branch, which is the outcome the spec gives for not migrating

check: consistency
target: spec
evidence: spec §The chart ("a chart at 2 on the shared `fr` branch would fail validation in every checkout that has not got this change"; "`fr epic save` raises the stamp itself"); epic/root.py:628 (`create` writes `artifact_kind("epic").current_version`); validate.py:211-223 (newer stamp fails, excused only for a feature in flight, and the shared epic root belongs to no feature); ci.yml:414.
scope: The hazard comes from the version bump this change introduces.
After merge, every `fr epic create`, and every `fr epic save` of a chart with the table, writes stamp 2 to the shared root. Every checkout on an older fr then fails `fr validate artifacts --allow-migratable`: open PR branches cut before the merge, and other operators' installs. Run from this unmerged workspace, it also breaks main's CI. The spec should name this as an accepted cost or limit it. One option: `create` keeps writing 1 until a table is added. The spec should also say that nothing writes the shared root from the PR branch before it merges.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The "table at stamp 1" refusal never runs in `fr validate`, and save's order of stamping and checking is unspecified

check: codebase
target: spec
evidence: spec §The chart ("The structure validator refuses the table at stamp 1"); validate.py:225-239 (a stale file returns before `_structure_issues`); validate.py:150-157 (`_in_memory` passes when the migration does not raise); root.py:734-787 (save runs `check_epic(path=copy)` on the unchanged copy, then writes `text`; its docstring says "The copy is never changed").
scope: Both gaps are in how this change's new rule is enforced.
Under the CI flag `--allow-migratable`, a stamp-1 chart holding the table is "stale, migratable" and passes, because the stamp-only hop accepts it. Older readers skip the table in such a file. The refusal has to live in the `epic_relationships` hop itself (it raises on a stamp-1 chart with the table), so `Migratable.verdict` fails it too. Separately, save has to raise the stamp before `check_epic` judges what it will write. Otherwise its own validator refuses the copy at stamp 1. The spec should say both.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Intake drops closed charts, so a binding target in a closed chart stays "unknown" and holds forever

check: codebase
target: spec
evidence: spec §The engine ("Its input is every chart (live and closed)… from what landed (`run_intake`), as each already does for one chart"); intake.py:105-114 (`_landed_charts` removes `closed(root)` and, under `repo`, reads only `held("epic")`); view.py:602-610 (live files only under repo; archived files are elsewhere); close.py:53-57 (a chart closes only when every child is delivered); intake.py:146-149 (an unreadable chart is an EpicError for every lookup); intake.py:191-229 (`work_on` collects spec links of `child.slug` only).
scope: Building the cross-chart input for intake is new work in this change, and doing it as intake does today gives a false hold.
A child that binds to a child of a closed chart (closed means delivered) is held as "child not there". The spec should say intake reads closed charts (archived under `repo`) at the landed ref as targets only. An unreadable closed chart should make only the rows aimed at it unknown, not every `fr run start --issue`, which `child_of`'s raise would otherwise do. A target child with no issue should be judged on the target epic's landed spec links, never on unlanded archives in the checkout.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · How intake classifies a needs row whose Decision cell is malformed is unspecified

check: consistency
target: spec
evidence: spec R3 ("binds when its Decision cell names a decision D<n> of its own chart"); §The engine ("A binding row whose ends are malformed holds, because intake does not run the validator"); intake.py:264-277 (no journal or validator on this path).
scope: This is the fail-closed rule for this change's new binding semantics.
The spec says malformed ends hold. It says nothing for a non-empty Decision cell that names a D the chart lacks, a withdrawn D, or a non-D token. Read literally ("names a decision of its own chart"), such a row is a suggestion and releases the child. The spec should state that intake treats any non-empty Decision cell as binding.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · `fr epic links` cannot keep "writes nothing": the migration gate runs before every `fr epic` verb

check: codebase
target: spec
evidence: spec R5 ("It writes nothing… under every placement"); commands/epic_cmd.py:3-6 (the group is not in READ_ONLY_COMMANDS, so the gate runs); trigger.py:100-118 (READ_ONLY_COMMANDS), trigger.py:321-332 (only `render` and publish without `--yes` count as epic previews); runner.py:456-481 (under `repo` every chart is owned, so stale charts are migrated).
scope: This is a new verb of this change with a promise its dispatch would break.
Under `repo`, after the bump, `fr epic links` migrates and commits stale charts before it runs. The spec should classify `links` in trigger.py: a preview like `render`, which refuses over stale artifacts, or read-only with an argued exemption. It should add trigger.py to the Design shape.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Adding EpicIndex.links breaks the facts validator unless index_data accepts the dumped form

check: codebase
target: spec
evidence: spec §The published index ("`find_index` validates it as strictly as the rest"; "`EpicIndex.links`, empty in older files"); index.py:69 (`payload.keys() != {"slug", "sub_features"}` refuses); triage/model.py:541-544 (`EpicIndex._valid_index` runs `index_data(self.model_dump(), …)`); collect_epics.py:51 (`EpicIndex.model_validate(asdict(parsed.data))`).
scope: The new field and the new strictness are this change's.
`model_dump` emits `links: []` for every index with no relationships. If `index_data` treats an empty or present `links` as strictly as a block, every collected facts file holding an epic stops loading. The spec should define the shape: a block omits `links` when it has no rows, a block carrying `links: []` is refused, and the facts form validates with an empty list, or an equivalent rule.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The order warning ignores undisclosed binding prerequisites, which contradicts R10

check: consistency
target: spec
evidence: spec R10 ("A binding prerequisite whose target is not disclosed is present and marked as undisclosed, so a reader never takes it as free"); §The published index ("`batch_warnings` adds an open, disclosed, binding target"); triage/epics.py:117-169 (warns only on needs it knows are open).
scope: This is a disagreement between two of the spec's own sections about new behaviour.
Under the Design, a batch member whose binding prerequisite is undisclosed gets no warning, so the board takes it as free. The spec should make batch_warnings report an undisclosed binding prerequisite as an unknown prerequisite, or narrow R10's promise to the machine line only.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The meaning of the machine-line fields `epic` and `issue` is undefined

check: consistency
target: spec
evidence: spec §The published index (`{id, kind, from, binding, epic, child, issue}`; "the disclosure… the target chart's parent issue number, the child id and its issue number"); R9 ("by issue number").
scope: This is the contract this change defines for #2317 and for its own refresh proof.
`epic` could be the target slug or the target's parent issue. `issue` could be the target child's issue or a `related #n`. The refresh proof re-renders from these fields, so they must carry exactly the disclosure the human text prints. The spec should name each field's value for each kind, and the null pattern of a disclosed chart whose target child has no issue.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The refresh proof trusts whatever disclosure the published block asserts

check: consistency
target: spec
evidence: spec §The published index ("renders each saved version with the disclosure recorded in the published block itself, the current version included"); publish.py:201-245 (today a match is fr's own render alone); check.py:136-138 ("index-behind… the saved chart of <rev>").
scope: This change weakens the existing drift guarantee. I am unsure how much it matters, so it is tagged in.
Today a block is "behind" only when it is byte-for-byte fr's render of a saved version. Under this design, an edit that changes a target number consistently in the human text and the `links` line is proven "fr's own" and is refreshed over, not reported as drift. Collect trusts the edited values until then. The spec should bound the recorded disclosure: rows the saved version holds, numbers that are null or a parent or child issue the target chart has recorded. When the match is the current version, `index-behind` should name the changed disclosure, not "the saved chart of" the current commit.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R13's "unless the chart has gained children" contradicts R12, which never offers when the chart has children

check: decisions
target: spec
evidence: q6-remember-decline ("offered again only when the operator asks or the chart gains children"); spec R12 ("It is not offered… when the chart has children"); R13.
scope: This is a disagreement inside the new skill contract.
Once the chart has children the parent-only offer never fires, so the R13 exception can never apply. To honour q6, the spec should say what gaining children re-enables: the existing publication steps, unaffected by the `parent-unpublished` discovery. It should also say how the skill decides "gained children" against the decline.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · R2's "an overview is never a prerequisite" has no check or state that enforces it

check: consistency
target: spec
evidence: spec R2 ("A wave, an overview or an imported decision is never a prerequisite"); the R8 list and the structure-validator list in §The chart name no such refusal; whether a chart is an overview is only known across charts (§The engine).
scope: A requirement of this change has no design behind it.
A binding `needs` to `epic:<overview>#S<n>` passes every listed check. The spec should add a cross-chart refusal (for example `needs` aimed at a chart that is some chart's `part-of` target) and say how it is enforced, or drop the clause.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Under quiet an unpublished chart is not private, but the skill text and the private-chart wording suggest it is

check: codebase
target: spec
evidence: spec R12 ("an overview or a private exploration can stay a chart only"), Verification ("a private overview absent from the published index"); epic/root.py:431-446 (every write is pushed to the remote `fr` branch); docs/epics.md:199-201 (the quiet link points to `fr`).
scope: This is accuracy of the skill text this change writes, and of its disclosure threat model.
Anyone who can read the repository can read every chart on the remote `fr` branch, published or not. R9 keeps names out of the issue tracker and collected facts, not out of the repository. The spec should say exactly that, and the skill should not tell an operator that keeping a chart unpublished makes it private.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · `fr epic check` over all live charts would rebuild the whole-repo input once per chart

check: consistency
target: spec
evidence: commands/epic_cmd.py:130-147 (calls `check_epic` once per live slug); spec §The engine (input is every chart, the unreadable slugs and every spec link); check.py:279-285 (the existing rule for repo-wide reads: "Read once per `fr epic check`, never once per epic").
scope: This is an asymptotically worse cost than needed, inside the new code.
Done per chart, the input means N charts parsed N times. The spec should say the engine input is built once per invocation and shared across the charts it checks, as `check_spec_links` already is.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · Saving the target chart can silently break another chart's binding row

check: consistency
target: spec
evidence: spec R8 (refuses a relationship to a child that does not exist); §The engine (checks run per source chart; "save passes its edited copy in place of the stored chart"); root.py:777 (save checks only the edited chart's own problems).
scope: I am unsure whether this is intended; incoming links are new with this change.
Chart B's save can remove or renumber S2 that chart A binds to. B lands clean, and from then on every `fr epic check` fails on A for a cause that lives in B. The engine already holds every chart, so the spec should decide: refuse B's save while a binding row elsewhere names the removed child, or at least report it on B's check.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · The Design shape omits files the Design changes

check: design-shape
target: spec
evidence: Design shape lists epic/{model,links,ready,check,intake,index,publish}.py, artifacts/{structure,registry,epic_relationships}.py, commands/epic_cmd.py, triage/{model,epics,render}.py; the Design changes `fr epic save` (epic/root.py:734), relies on `create` writing the current version (root.py:628), and needs a gate classification for `links` (trigger.py:321-332); docs/epics.md:56 shows `fr_schema: 1` as the example stamp.
scope: The shape has to match this change's Design.
The shape should add epic/root.py, artifacts/trigger.py (s6) and, if the status text moves there, epic/status.py. The guide's example chart and its stamp text should move to 2 with the bump.

<!-- fr:journal kind=finding scope=spec id=s17 created=2026-12-29T23:04:31+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · The candidate scenarios do not walk R10, R11, R13 or R15, which the acceptance rows claim they cover

check: consistency
target: spec
evidence: spec §Verification (epic-links.sh: overview and siblings, held and ready children, an unreadable target, a cycle, a private overview; epic-parent-only.sh: preview, decline, create, refusal, reuse); acceptance.yaml rows epic-links-public-index ("can be refreshed after a related chart is published", R9-R11) and epic-parent-only-publication (R12-R15); Test Plan ("every requirement is exercised before the merge by the candidate scenarios").
scope: The verification promise is this change's own.
No scenario step publishes the related chart and refreshes (R11), checks the `links` machine line or the batch order warning (R10), checks that a recorded decline suppresses the next offer (R13), or reads `fr epic status` / board "awaiting design" (R15). The Verification should list these steps, or the rows' origins should be narrowed to what is walked.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-29T23:04:31+00:00 -->
### spec-review · review · independent spec review: 17 findings

verified:
- packages/fr/src/fr/epic/model.py:21-28 — SECTIONS order Brief…Open questions, Non-goals (the table fits between them)
- packages/fr/src/fr/epic/model.py:182-248 — parse_epic records unknown sections and refuses only grammar
- packages/fr/src/fr/artifacts/structure.py:818-836 — validate_epic exists and skips unknown sections
- packages/fr/src/fr/epic/check.py:93-120 — check_epic(…, ready_for, issues, path) with the groups structure, decisions, cross_file, readiness
- packages/fr/src/fr/epic/check.py:193-199 — a "withdrawn" decision row is a known concept
- packages/fr/src/fr/epic/check.py:212-236 — a decision is the operator's (`decided_by=operator`) or a checked import
- packages/fr/src/fr/epic/ready.py:20-42 — the IssueStates port, OfflineIssues, delivered()
- packages/fr/src/fr/epic/ready.py:70-85 — ready() is the same-chart Needs/Blocks rule
- packages/fr/src/fr/epic/intake.py:252-286 — run_intake judges readiness on what landed
- packages/fr/src/fr/epic/intake.py:129-158 — child_of reads every landed live chart
- packages/fr/src/fr/epic/index.py:104-127 — find_index validates strictly
- packages/fr/src/fr/epic/index.py:130-178 — render_index(epic, slug, file_link, repo); the machine line is {slug, sub_features}
- packages/fr/src/fr/epic/publish.py:201-245 — Source.superseded is the byte-for-byte refresh proof
- packages/fr/src/fr/epic/publish.py:120-121 — stealth refuses render and publish
- packages/fr/src/fr/epic/check.py:136-138 — index-behind problem code
- packages/fr/src/fr/epic/root.py:734-787 — fr epic save checks the copy and lands it
- packages/fr/src/fr/epic/close.py:53-58 — closing requires children, all delivered
- packages/fr/src/fr/artifacts/registry.py:809-821 — epic kind current_version 1, viewed_as_itself
- packages/fr/src/fr/artifacts/registry.py:1243-1245 — only `fr migrate artifacts` writes the shared epic root
- packages/fr/src/fr/artifacts/validate.py:211-239 — newer stamp fails; stale is migratable under the flag
- .github/workflows/ci.yml:414 — CI runs `fr validate artifacts --allow-migratable`
- packages/fr/src/fr/artifacts/trigger.py:100-118,321-332 — READ_ONLY_COMMANDS; epic preview classification
- packages/fr/src/fr/commands/epic_cmd.py:99-111,114-155,164-189,230-269 — publish, check --ready/--offline, child, status
- packages/fr/src/fr/commands/run_cmd.py:1329-1353 — `fr run start --issue` goes through admit_run_child
- packages/fr/src/fr/acceptance/logical.py:4-8 — the `epic:<slug>[#D<n>|#S<n>]` logical grammar
- packages/fr/src/fr/triage/model.py:144 — FACTS_SCHEMA 27, already on released main, so 28 is the next number
- packages/fr/src/fr/triage/model.py:535-544 — EpicIndex and its index_data validator
- packages/fr/src/fr/triage/epics.py:57,117 — EpicRelationships.batch_warnings
- packages/fr/src/fr/triage/collect_epics.py:37-60 — collection keeps the parsed index data
- packages/fr/src/fr/triage/render.py:1156-1170 — the ranked-feature state cell
- packages/fr/src/fr/gates.py:27 — `developer` is a gate
- plugins/super-fr/skills/fr-wayfinding/SKILL.md:92-105 — the offline review and publication steps the new step sits between
- docs/epics.md:179-245 — publication, refresh and index-behind guide sections
- spec — `## Test Plan` heading exact; no post-merge command outside Test Plan/Verification; q1-q5, q7 and q8 honoured

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-29T23:04:31+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · Suggested by the spec reviewer: unreadable, closed and undisclosed targets must fail closed on every path

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-29T23:04:31+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · Suggested by the spec reviewer: two scenarios carry every requirement

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The epic 1 -> 2 bump does not stop an older fr from calling a held child ready

The spec now states the real limit: the stamp only fails validation in an older fr, whose run start still releases the child. Accepted, and the guide tells to upgrade every host first.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: create and save will put stamp-2 charts on the shared fr branch, which is the outcome the spec gives for not migrating

The spec says the unmerged branch writes nothing to the shared epic root, and that create writes the current stamp after release as for every kind.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The "table at stamp 1" refusal never runs in `fr validate`, and save's order of stamping and checking is unspecified

The hop itself refuses a stamp-1 chart with the table, and save raises the stamp in the text it checks and writes.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Intake drops closed charts, so a binding target in a closed chart stays "unknown" and holds forever

Intake reads closed and archived charts as targets only; an unreadable one makes only its rows unknown; landed specs alone judge a child with no issue.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: How intake classifies a needs row whose Decision cell is malformed is unspecified

Any non-empty Decision cell binds for the engine.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: `fr epic links` cannot keep "writes nothing": the migration gate runs before every `fr epic` verb

The verb is classified like `fr epic render`: it refuses over stale artifacts and never migrates. trigger.py is in the shape.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Adding EpicIndex.links breaks the facts validator unless index_data accepts the dumped form

A block omits the key and refuses an empty list; the facts form accepts an empty list.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The order warning ignores undisclosed binding prerequisites, which contradicts R10

batch_warnings marks a member with a binding prerequisite that has no known issue, and the warning says so.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The meaning of the machine-line fields `epic` and `issue` is undefined

Every field is defined per kind, with the null patterns.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The refresh proof trusts whatever disclosure the published block asserts

The recorded disclosure counts only when undisclosed or equal to what the target chart holds; the index-behind message names a changed related issue.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R13's "unless the chart has gained children" contradicts R12, which never offers when the chart has children

The decline covers the parent-only offer; ordinary publication is open again once children exist.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: R2's "an overview is never a prerequisite" has no check or state that enforces it

R2 now says that membership, a wave or an import creates no prerequisite. It forbids no row.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Under quiet an unpublished chart is not private, but the skill text and the private-chart wording suggest it is

R12 and the published-index section say an unpublished chart is readable in the repository and is not private.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: `fr epic check` over all live charts would rebuild the whole-repo input once per chart

The input is built once per command.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: Saving the target chart can silently break another chart's binding row

The check of the named chart refuses when a child that another chart names is missing, so save refuses too.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: The Design shape omits files the Design changes

root.py and trigger.py are in the shape. The guide's example stamp is part of the docs work.

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2026-12-29T23:04:31+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: The candidate scenarios do not walk R10, R11, R13 or R15, which the acceptance rows claim they cover

The scenarios list refresh, machine line and status; the rest names its integration test, and the text says what the skill rule leaves unproven.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-29T23:05:05+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  epic-links-discovery: developer
  epic-links-integrity: developer
  epic-links-public-index: developer
  epic-links-readiness: developer
  epic-parent-only-publication: developer
row_kinds:
  epic-links-discovery: candidate
  epic-links-integrity: candidate
  epic-links-public-index: candidate
  epic-links-readiness: candidate
  epic-parent-only-publication: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-epic-relationships--epic-relationships-p2 created=2026-12-29T23:07:28+00:00 -->
### phase-split-2026-12-batch-epic-relationships--epic-relationships-p2 · decision · review-size: phase 1 is near 2000 lines, and the published index is the part that leaves the repository

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-epic-relationships--epic-relationships-p3 created=2026-12-29T23:07:36+00:00 -->
### phase-split-2026-12-batch-epic-relationships--epic-relationships-p3 · decision · ask: parent-only publication is issue 2325, a request of its own

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-epic-relationships--epic-relationships-p1 created=2026-12-29T23:07:44+00:00 -->
### tier-2026-12-batch-epic-relationships--epic-relationships-p1 · decision · Phase 1 changes the readiness gate that every run start on an epic child relies on, and moves an artifact kind

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-30T06:14:16+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate scenarios and the suite exercise the commands before the merge, and the skill text is reviewed there.

Reason: the step declares nothing to walk (recorded at deliver, R10)
