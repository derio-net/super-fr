<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-issue-filters

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-01T21:23:59+00:00 input=true -->
### brief · discovery · Issue super-fr#2313: Triage experience S4 issue-filters

Title: Triage experience: S4 issue-filters

Body: Separate issue and PR searches. Expose Not done, Awaiting live, parking reasons, duplicates and debt. Support grouping, sorting, OR within a filter and AND across filters, with total (matching) counts.

Batch brief: S4: separate issue and PR searches, show parking and debt, and make filter counts explicit. Deliver #2313 as the published triage-experience child S4 of #2309. Use epic child intake and the published decisions; build on the shared shell and earlier children. Cover parking, awaiting live, debt, duplicates and the chart's filter and grouping semantics. Verify in a browser with realistic data and preserve existing links. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=discovery scope=spec id=earlier-words created=2027-01-01T21:23:59+00:00 -->
### earlier-words · discovery · What the operator asked for in the fr-operations exploration

From the fr-operations epic journal: the filters must be an OR within one filter; "I would like to easily see e.g. all issues that are NOT done", with counts such as "147 (33)", that is all (filtered); "The ones that are parked, why are they parked?"; and the search under Backlog by tier should not also act on Awaiting live and PRs. The ranked features list is S6's.

<!-- fr:journal kind=decision scope=spec id=two-sides created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### two-sides · decision · A switch between Issues and Pull requests, each with its own search, filters, sort and views

Operator, round 1 question 1. Old links to the PRs section or a CI filter open the pull request side. Not taken: two bars on one page; a separate page.

<!-- fr:journal kind=decision scope=spec id=one-list created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### one-list · decision · One list holds every issue once, with Group by; tier is the default grouping

Operator, round 1 question 2. Parked, Awaiting live, Duplicates and Owed are groups after the tiers, so a parked issue leaves its tier. Group by state, stage, theme, severity, size, kind, repo or nothing. Old section links still work. Not taken: separate sections with grouping of the backlog alone.

<!-- fr:journal kind=decision scope=spec id=not-done created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### not-done · decision · Three states, and a first visit hides only Done

Operator, round 1 question 3: Not done, Awaiting live, Done; the start shows the first two. Not taken: Not done alone at the start; everything at the start.

<!-- fr:journal kind=decision scope=spec id=parking-reason created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### parking-reason · decision · The parking reason is the ranking's note, else its detail, with no change to the ranking file

Operator, round 1 question 4. "No reason recorded" when both are empty. Filter by parked with or without a reason. Not taken: a new reason field with fixed values.

<!-- fr:journal kind=decision scope=spec id=debt-rows created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### debt-rows · decision · Owed issues and the debt report are rows with a Debt filter, and the Debt figures link to it

Operator, round 1 question 5. Not taken: figures only.

<!-- fr:journal kind=decision scope=spec id=counts-everywhere created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### counts-everywhere · decision · total (matching) on headings, groups and filter values, on Issues, Overview and Origins

Operator, round 1 question 6. The total alone while no filter is in use. Not taken: Issues only; headings only.

<!-- fr:journal kind=decision scope=spec id=verification created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### verification · decision · Verified with the candidate strategy and browser evidence, no gate

Operator, round 1 question 7.

<!-- fr:journal kind=decision scope=spec id=light-path created=2027-01-01T21:23:59+00:00 decided_by=operator -->
### light-path · decision · One agentic phase, so the light path

The list, the sides and the counts share one script and the same rows, so none is reviewable apart.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2027-01-01T21:23:59+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · Which side and grouping an old address, view or anchor opens can only be caught by script tests

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-01T21:23:59+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Outside authors' issues and free ranking text reach new rows, and the address and storage steer more state

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2027-01-01T21:23:59+00:00 lens=simplicity step=brainstorm -->
### lens-simplicity-1 · lens · One bar becomes two and sections become groups; no second convention may remain

<!-- fr:journal kind=finding scope=spec id=s1 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Dropping parked and awaiting-live from ISSUES_GENERATED breaks Overview manifests that name them

check: codebase
target: spec
evidence: render.py:311 `OVERVIEW_MOVED = dict.fromkeys(ISSUES_GENERATED, "issues")`; fragments.py:306-309 (moved) vs :323-324 (unknown name → load → missing); commands/triage_cmd.py:1439 `manifest entry {name} has no file`; spec Design "One list" and R13
scope: the Design's own edit to ISSUES_GENERATED causes it
Today an Overview manifest that names `parked` or `awaiting-live` gets the note "now on the Issues page; skipped". Once the two names leave ISSUES_GENERATED, OVERVIEW_MOVED no longer holds them, so such a manifest falls through to a missing fragment file and a warning. R13 and the `merged` map only cover the Issues manifest. Keep both names in OVERVIEW_MOVED (mapped to `issues`), say so in R13, and add an Overview-manifest case to P1.T1.S1.

<!-- fr:journal kind=finding scope=spec id=s2 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The new `merged` map repeats the existing `renamed` map, and its caller is missing from the design

check: codebase
target: spec
evidence: fragments.py:229-241 (`renamed`: an old section name to its new one on this page, noted), :348 `renamed_notes`; commands/triage_cmd.py:1426-1444 `_page_manifest` passes only `moved` and prints only `moved_notes`; Design shape lists only `fragments.py # resolve_manifest(merged=)`
scope: the spec adds this map; lens-simplicity-1 says no second convention may remain
resolve_manifest already takes `renamed`, which maps a retired section name onto the section that now holds it and writes a page note. `parked → backlog` and `awaiting-live → backlog` are exactly that case. Either reuse `renamed` (with R13's wording in its note) or say why a third map is needed. Whichever map is used, `_page_manifest` in commands/triage_cmd.py must pass it and print its notes. Add that file to the Design shape.

<!-- fr:journal kind=finding scope=spec id=s3 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The inspector finds the sticky bar through the first `div.fbar`, and the spec changes only `/`

check: codebase
target: spec
evidence: inspector.py:426-435 `barHeight()` uses `document.querySelector("div.fbar")`; inspector.py:680 `search()` uses the first `input[type="search"]`; Design shape `inspector.py # / finds the bar that shows`; R16 "Changing side … keeps an open inspector"
scope: the two-bar page this change adds breaks it
barHeight() keeps the reader's place while the inspector opens, narrows or steps (S2 R3). On the Pull requests side it would measure the hidden Issues bar and ignore the PR bar that is stuck, so the used item slides under that bar. The design should say that both `search()` and `barHeight()` read the bar of the side that shows. P1.T2.S1 should test keeping the place on the Pull requests side.

<!-- fr:journal kind=finding scope=spec id=s4 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The switch is "at its top" in R1 but "before the bars" in the Design, and the bars follow the manifest order

check: consistency
target: spec
evidence: R1 "a switch at its top"; Design "Before the bars stands the switch"; filters.py:169-174 `place` puts a bar before the first section it acts on; render.py:304-306 default order puts `possible-duplicates` before `backlog` and `prs` last; a manifest may put `prs` first
scope: the placement is the spec's new design
With today's `place`, the Issues bar stands after Possible duplicates, which is a section of the Issues side. A switch "before the bars" would then sit below that section, not at the top of the page. When a manifest orders `prs` before `backlog`, which bar comes first is undefined too. Say where the switch stands (for example before the first generated or authored section) and where each side's bar stands relative to it and to the sections of its own side that it does not filter. Add a render test for both orders.

<!-- fr:journal kind=finding scope=spec id=s5 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The tier filter's `unranked` value would select closed and untrusted issues that the Unranked group leaves out

check: consistency
target: spec
evidence: render.py:436 `"tier": [str(judgement.tier) if judgement else "unranked"]`; check.py:568-572 (unranked = open, unjudged, not set apart); R2 (Other = closed unjudged and not admitted); R7 keeps "today's … tier" filter; R12 old addresses and saved views keep working
scope: this change is what makes closed unjudged and untrusted issues rows
Today the only unjudged rows are the Unranked ones, so `tier=unranked` means "open, admitted, not ranked". Once every issue has a row, the same value also catches hundreds of closed unjudged issues and the untrusted ones in Other. Then the Tier menu's count for "unranked" disagrees with the Unranked group, and an old `tier=unranked` link or view shows something else. Define the tier value of an issue in Other (for example `not set`), keep `unranked` equal to the Unranked group, and test it in P1.T1.S1.

<!-- fr:journal kind=finding scope=spec id=s6 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The five new built-in views in R14 are named but not defined

check: consistency
target: spec
evidence: R14 "Not done, Awaiting live, Parked, Duplicates, Debt"; render.py:245-253 (S2's views are defined by the filter values they select); P1.T2.S1 and P1.T3.S1 test no built-in view
scope: the new views are this change's
The spec does not say what the new views select. Does "Not done" include Awaiting live, as the start filter does? Is "Parked" the parked filter with both reason values, or kind=parked, which also matches closed issues? Does "Duplicates" include "has judged duplicates" or "possible duplicate"? Does "Debt" include debt reports? Give each view its filter values, as S2 did, and add a test that applying each view shows those rows.

<!-- fr:journal kind=finding scope=spec id=s7 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Old PR addresses, remembered entries and views carry an Issues sort that the Pull requests side will name as left out

check: consistency
target: spec
evidence: filters.py:455 `out.sort = sorter ? [st.sort] : null` (every changed S2 address carries `sort=`); filters.py:354-356 (an unknown sort is dropped and named); R4 PR sorts "as listed, oldest, number"; R12; Design "an entry … that uses only pull request filters is moved"; plan P1.T2.S1 `conflicts=yes&sort=priority`
scope: the PR side's sort list and the move of old entries are this change's
Every S2 address with a CI or conflicts filter reads like `#ci=fail&sort=priority`. The same holds for remembered entries and saved views. On the Pull requests side `priority` and `cheap` are not sorts, so each old link, moved entry and saved view would open with a "Left out … sort priority" note, although R12 says they keep working. Say how an Issues-only sort is read there: as "as listed" without a note, or give "as listed" the id `priority`. Also say that an entry or address with no filter at all (`filter=none`, or a sort alone) is not "only pull request filters".

<!-- fr:journal kind=finding scope=spec id=s8 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Two merged acceptance rows say that duplicates are listed under Parked, which R2 makes false

check: consistency
target: spec
evidence: features/2026-10/batch-triage-dedupe/acceptance.yaml:47-50 `triage-dedupe-board` "lists every judged duplicate under Parked"; features/2026-10/batch-triage-pages-goal/acceptance.yaml:10-14 `triage-severity-and-duplicates` "lists duplicates under Parked" (test `test_a_duplicate_leaves_the_tier_sections_and_is_listed_under_parked`); R2 (Duplicates is its own group)
scope: R2 falsifies them
The Verification says the moved tests "are evidence for other rows, so what they check stays". For these two rows that is not true: what they assert changes. Name both rows in the spec and give each a `reword` amendment and the renamed test, as S2 did for `triage-origins-groups-prs`. P1.T5.S1 should list them rather than refer to them generically.

<!-- fr:journal kind=finding scope=spec id=s9 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · State Done counts an open issue whose PR merged as finished, so the start filter hides it

check: decisions
target: spec
evidence: R5 "Done (its stage is closed or merged)"; stage.py:62-79 `derive_stage` gives `merged` to an open issue with a merged PR; render.py:118 `DONE`; spec intro "missing evidence is never read as completion"; decision not-done (defines no Done); plan P1.T1.S1 "an open issue whose PR merged"
scope: unsure, since it keeps the old Done view's meaning; tagged in because the start filter now hides these issues by default
An issue that is still open after its PR merged has no closing evidence. It is usually a `Refs` or partial fix, and the `native.unfinished` guard in derive_stage exists for such cases. Before, it counted as Done only inside an opt-in view. Now the start filter hides it from the first view of the page. Either make state Done mean closed, with an open merged issue counting as Not done, or give in the spec the reason this is completion under the epic's rule.

<!-- fr:journal kind=finding scope=spec id=s10 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R7 says a duplicate's row names its original, but the design does not say where or how

check: consistency
target: spec
evidence: R7 "A duplicate's row names its original"; records.py:239-240 (the record already has `Duplicate of <link>`, inside `.record`); inspector.py:325-329 `listed` (a link outside `.record` is a j/k stop); Design gives the parked line "no linker" for exactly this reason; no plan step tests it
scope: the requirement is new in this change
If the original is named in the row's summary as a link, it becomes a j/k stop. The design avoids that for the parking reason but says nothing about the duplicate line. If the existing record text is meant to satisfy R7, the spec should say so. Otherwise, define a summary line in inline text without a linker, like the reason line, and add it to P1.T1.S1.

<!-- fr:journal kind=finding scope=spec id=s11 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Task 5 of the plan follows no red → green → refactor order and gives no reason

check: plan
target: plan
evidence: 01.yaml P1.T5.S1-S3 (scenario, browser, docs); tasks 1-4 are each Red/Green/Refactor
scope: the plan's shape is part of this change
On the light path the single agentic phase's tasks run red → green → refactor or carry a reason. Task 5 does neither. Either write the scenario first as the failing check (red: its assertions fail against the current render) and say why there is no refactor step, or add a line giving the reason that this task is verification and docs only.

<!-- fr:journal kind=finding scope=spec id=s12 created=2027-01-01T21:44:09+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · P1.T5.S3 adds a change fragment, but the phase's files do not list `.changes/`

check: plan
target: plan
evidence: 01.yaml P1.T5.S3 "add the change fragment (minor)"; 01.yaml phase.files (no `.changes/*`); the repo's fragments live in `.changes/` (e.g. `.changes/feat-herdr-core-runner.yaml`)
scope: the plan's own file list
The phase writes a file outside its declared `files`. Add `.changes/*` so the file list, and any overlap check that reads it, matches what the phase writes.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2027-01-01T21:44:09+00:00 -->
### spec-review-1 · review · independent spec review: 12 findings (s1-s12)

findings: s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, s11, s12
verified:
- render.py:237-243 — ISSUES_SORTS (priority, cheap, oldest, number)
- render.py:245-253 — ISSUES_VIEWS (In flight … Conflicts), Done = stage in DONE
- render.py:118 — DONE = {closed, merged}
- render.py:260 — ISSUES_ACTS (backlog, awaiting-live, prs)
- render.py:265-286 — _issues_dims (stage, tier, size, severity, theme, verified, ci, conflicts)
- render.py:304-306 — ISSUES_GENERATED holds parked and awaiting-live
- render.py:403-460 — _row: data-item, data-f-*, data-order/cxrank/filed/num
- render.py:477-492 — _section, fold id backlog-tier-<n> and backlog-tier-unranked
- render.py:504-540, 543-561 — _pr_row, _prs_section, fold id `prs`
- render.py:982-1001 — _parked: open, not set apart, kind parked or duplicate_of; plain list
- render.py:1219-1242 — _debt_panel and its per-repo figures (_debt_repo 1150)
- render.py:1245-1263 — _awaiting_live, fold id `awaiting-live`
- render.py:1358-1388 — backlog builder; tiers keep parked-kind issues (the second showing), drop duplicates and set-apart; title "Backlog by tier"
- render.py:1426-1470 — _page passes record_keys for the issues without a row (the templates)
- sets.py:20-45 — is_awaiting_live, is_debt_digest, is_owed, is_set_apart (all open-only)
- debt.py digest_for, is_trusted_digest — the debt report
- check.py:561-572 — classify, unranked = open, unjudged, not set apart (admitted)
- check.py:650 — candidates (possible duplicates)
- stage.py:20-79 — STAGES, derive_stage
- model.py:1276-1294 — Judgement.tier (required), note, detail, kind, duplicate_of
- model.py:2538-2542 — tiers are declared, so every judged tier has a fold
- model.py:458 — PullRequest.created_at (oldest PR sort is buildable)
- filters.py:63-68 value_id; :70 item_attrs; :101-154 filter_bar; :169 place
- filters.py:270-905 — FILTER_SCRIPT drives the first div.fbar and every [data-item]; KEY fr-triage:<scope>:<page>: (:275); fr:anchor (:862) and fr:state (:878) listeners
- components.py:330-418 — FOLD_SCRIPT, data-rev/seen, shown() over ancestor details only
- components.py:681-706 — fold(id_, title, count, body, open_, heading, items)
- components.py:776 — Linker, inspect set
- records.py:64 inline; :239-240 Duplicate of; :312 Records; :385 forge_records
- inspector.py:383-396 items() for j/k in DOM order, checkVisibility
- origins.py:739-752 — GROUP_COUNT_SCRIPT writes the matching number alone
- origins.py:1073-1099 — issue-group-<cat> folds
- fragments.py:229-336 — resolve_manifest(moved, renamed); :339 moved_notes
- commands/triage_cmd.py:1426-1444, 1494-1498 — _page_manifest and its callers
- docs/explainers/fr-triage.md, plugins/super-fr/skills/fr-triage/SKILL.md, .opencode/skills/fr-triage/SKILL.md, .hermes/skills/fr/fr-triage/SKILL.md, scripts/sync-{opencode,hermes,readme}.py — exist
- tests/unit/test_triage_filters.py (node harness), tests/unit/test_triage_render.py, tests/integration/test_scenarios.py — exist
- decisions two-sides, one-list, not-done, parking-reason, debt-rows, counts-everywhere, verification, light-path — reflected in R1-R14 and the Verification (apart from s9)
- acceptance.yaml — every row is in phase 1's acceptance list; issue-filters-docs is verify none; no gate lines
- "## Test Plan" heading is exact; no post-merge prose outside it

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2027-01-01T21:44:09+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Dropping parked and awaiting-live from ISSUES_GENERATED breaks Overview manifests that name them

R13 and the Design: OVERVIEW_MOVED keeps both names; the Verification names the Overview-manifest test.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2027-01-01T21:44:09+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The new `merged` map repeats the existing `renamed` map, and its caller is missing from the design

The third map is gone: the Issues manifest uses `renamed` (both names to `backlog`), `_page_manifest` passes it and says its notes, and triage_cmd.py is in the shape.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2027-01-01T21:44:09+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The inspector finds the sticky bar through the first `div.fbar`, and the spec changes only `/`

The Design says `search` and `barHeight` take the bar that shows; the Verification names the kept-place test on the Pull requests side.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2027-01-01T21:44:09+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The switch is "at its top" in R1 but "before the bars" in the Design, and the bars follow the manifest order

The switch is the first thing in the body; each bar stands directly before the section it filters, in either manifest order; a render test covers `prs` first.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2027-01-01T21:44:09+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The tier filter's `unranked` value would select closed and untrusted issues that the Unranked group leaves out

R7: `unranked` stays equal to the Unranked group; an unjudged issue elsewhere has the tier "not set"; tested.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2027-01-01T21:44:09+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The five new built-in views in R14 are named but not defined

R14 defines each built-in view by what it selects; the node tests apply each one.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2027-01-01T21:44:09+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Old PR addresses, remembered entries and views carry an Issues sort that the Pull requests side will name as left out

R12 and the Design: a sort the Pull requests side lacks reads as "as listed" with no message; an entry or address with no filter is not a pull request one.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2027-01-01T21:44:09+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Two merged acceptance rows say that duplicates are listed under Parked, which R2 makes false

The Verification names both rows and their reword amendments and moved test levels.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2027-01-01T21:44:09+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R7 says a duplicate's row names its original, but the design does not say where or how

R7 and the Design: plain text in the summary, `duplicate of <key>`, no link there.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2027-01-01T21:44:09+00:00 state=refuted resolves=s9 -->
### s9-resolved · finding [refuted] · resolves s9: State Done counts an open issue whose PR merged as finished, so the start filter hides it

The operator chose this definition: the offered answer to question 3 read "Done (closed or merged)". The stage `merged` is given only when a PR that names the issue merged and no sub-issue is unfinished (stage.py:62-79), so evidence is present, not missing. An issue that still waits for its walk is Awaiting live, never Done. R5 now states the condition.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2027-01-01T21:44:09+00:00 state=refuted resolves=s11 -->
### s11-resolved · finding [refuted] · resolves s11: Task 5 of the plan follows no red → green → refactor order and gives no reason

Each step sequence without a refactor step owes its reason in the phase step record (`refactor:`), not in the plan; the resolve of the phase enforces it. Task 5 writes the scenario, the browser evidence and the docs.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2027-01-01T21:44:09+00:00 state=refuted resolves=s12 -->
### s12-resolved · finding [refuted] · resolves s12: P1.T5.S3 adds a change fragment, but the phase's files do not list `.changes/`

Under the quiet placement the fragment is `change.yaml` in the feature directory on the `fr` branch (as batch-triage-interactions has it), outside the product tree, so the phase files are right.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2027-01-01T21:44:44+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  issue-filters-counts: none
  issue-filters-docs: none
  issue-filters-links: none
  issue-filters-list: none
  issue-filters-not-done: none
  issue-filters-offline: none
  issue-filters-parked-debt-duplicates: none
  issue-filters-sides: none
row_kinds:
  issue-filters-counts: candidate
  issue-filters-docs: none
  issue-filters-links: candidate
  issue-filters-list: candidate
  issue-filters-not-done: candidate
  issue-filters-offline: candidate
  issue-filters-parked-debt-duplicates: candidate
  issue-filters-sides: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2027-01-02T11:05:02+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
