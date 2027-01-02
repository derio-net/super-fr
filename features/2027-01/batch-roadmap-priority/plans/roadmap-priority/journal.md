<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-roadmap-priority--roadmap-priority

<!-- fr:journal kind=decision scope=plan id=p1-skill-stamp created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-skill-stamp · decision · Schema 23 restamps the fr-triage skill and the explainer's example in phase 1 (phase 1)

`test_fr_triage_skill_schema` and `test_fr_triage_skill_example` pin the skill's `schema: N` and
`**Schema N:**` to JUDGEMENTS_SCHEMA, so the bump to 23 changed `schema: 22` to 23 in the skill,
its `.opencode/` and `.hermes/` mirrors (kept byte-identical) and `docs/explainers/fr-triage.md`,
with one sentence naming the three keys. Describing Roadmap, the keys and when to set
`assessed_at` (R21) stays phase 2's.

<!-- fr:journal kind=decision scope=plan id=p1-one-resolver created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-one-resolver · decision · EpicRelationships.resolve is the one join; a group's only id joins a tracked epic (phase 1)

`EpicRelationships(facts, charts=None, features=())` resolves every entry (`resolve`), a chart to
its issue (`chart_issue`), an issue to its chart (`issue_chart`) and what an index and a chart
list (`listed`). `members`, `checks`, `ranked_epics` (collect) and `roadmap.initiatives` all ask
it. A group whose only id is a tracked epic (a published index, an issue a chart names, or an
issue an entry names as `epic`) resolves to that epic, so `members()` gives the epic's native
children: `check` places them and Next up offers them (R2, R20). `check` now passes the ranking
(`features=`), so it joins as Roadmap does.

<!-- fr:journal kind=decision scope=plan id=p1-join-rules created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-join-rules · decision · When a chart file and an index disagree, or a name fits more than one, nothing joins (phase 1)

A chart's issue comes from its file, else from the one index carrying its slug. Nothing joins
through the chart when: two indexes in one repo carry its slug; two charts name one issue; the
file names I but the index with its slug is on J; or the file names I but I's index carries
another slug. A chart-named entry then has unknown members and the card carries the reason in
`problems`; an issue card with a problem is anchored by number
(`initiative-<repo>-<n>`), not by slug. A repo name two scope repos share joins nothing either.

<!-- fr:journal kind=decision scope=plan id=p1-progress-order created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-progress-order · decision · Progress is unknown whenever anything is unknown, even beside open issues (phase 1)

`progress`: `unknown` when `unknown` holds anything (a join problem, a child list not read in
full, a member not collected or of a state the forge did not give, the epic's own state, a chart
with no issue that cannot be read or is not there); else `completed` by the R12 rule; else
`awaiting-design` (an open epic with a complete empty list and no listed sub-feature, or an open
chart with no issue and no sub-feature); else `open`. An empty group is `open` with no members.
For an initiative with an epic issue, an unread chart branch does not make it unknown: the index
lists its sub-features; the repo's unread reason is on `RepoCharts.unread` for the page.

<!-- fr:journal kind=decision scope=plan id=p1-no-working-tree created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-no-working-tree · decision · A clone with no fetched branch for its charts is unread, never read from its working tree (phase 1)

`landed()` falls back to the checkout's files when the view has no ref (`repo` placement, no
remote branch). `read_charts` does not take that path: it answers "no fetched branch holds its
charts (no remote, or none fetched)", since R18 reads the last fetched commit and a working
tree may hold an unreviewed edit.

<!-- fr:journal kind=decision scope=plan id=p1-clone-here created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-clone-here · decision · Checkout.here(repos) owns the clone-this-command-runs-in lookup (phase 1)

`local_ci_none`, `board_final_envs`, `board_gated` and `read_charts` call
`fr.triage.gitseam.Checkout.here`, which treats "no such remote" as no clone and raises
`NotAClone`/`GitError` otherwise, each caller keeping its own answer to a failure.
`board_reads` keeps its own lookup: it takes the driver's checkouts first and reports a broken
clone per repo, a different contract.

<!-- fr:journal kind=discovery scope=plan id=p1-check-green-early created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-check-green-early · discovery · Task 4's check half was green before its code: Task 3's resolver already served it (phase 1)

`checks()` and `unplaced_issues` call `EpicRelationships.resolve`/`members`, which Task 3 made the
one resolver, so the R20 check tests (epic ranked by issue, chart or only id; its issues placed)
passed when written. Only the collect half was red (`ranked_epics` passed nothing for a chart
entry) and went green with `ranked_epics` in `collect_into`.

<!-- fr:journal kind=discovery scope=plan id=p1-yaml-hash-issue created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-yaml-hash-issue · discovery · A chart's unquoted `issue: #10` is a YAML comment: the chart then has no issue (phase 1)

In front matter `issue: #10` parses as an empty value. The roadmap fixtures quote it. A hand-written
chart with the bare form reads as unpublished, which Roadmap would show as a chart with no issue.

<!-- fr:journal kind=discovery scope=plan id=p1-live-sanity created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-live-sanity · discovery · On a copy of the live scope: 75 initiatives, every one of the 69 entries on a card (phase 1)

`initiatives()` over copied facts and judgements with the real charts (read from the feature
worktree's clone, nothing fetched): 75 initiatives; 69 ranked entries, each on one card; unranked:
the 4 open published epics with no entry (operational-observability, python-architecture,
python-performance, remote-operations), fr-operations (chart, no issue) and
metadata-off-product-branch (#1934). 32 completed, 40 open, 3 awaiting design, 0 unknown; 3
parked by their issues; 7 share issues; no join problem.

<!-- fr:journal kind=discovery scope=plan id=p1-phase2-callers created=2027-01-01T22:47:44+00:00 phase=1 -->
### p1-phase2-callers · discovery · Phase 2 still has to route Next up and the Issues table through the initiatives (phase 1)

`views.next_up` and `render._features_table` still build `EpicRelationships(facts)` per render with
no charts and count with `Members.counts`. Phase 2 hands `next_up` the initiatives (design) and
removes `_features_table` (R17); `Members.counts` goes with it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2027-01-01T22:47:44+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the change is one call in collect_into and one function beside the resolver it asks (ranked_epics); check.py only passes the ranking to EpicRelationships, so nothing was left to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Index- or chart-listed issues missing from a complete native list are ignored: open work reads completed, awaiting-design or parked (phase 1)

**p1-r1 (P1): listed issues that are not native children are ignored.** `triage/roadmap.py:227-236`, `:256-277`
- When the native list is complete, `build` drops the issues that the index and chart list.
- Closed epic #10, native `{11: closed}`, index `S1→#11, S2→#12`, #12 open: `completed`, and #12 is not on the card.
- Open epic, native `{}`, index `S2→#12`: `awaiting-design`, although it has a sub-feature. `Members.awaiting_design` has a `charted` check for this case.
- Native `{11: open, parked}`, index also lists #12, open and not parked: parked "by issues".
- **Fix:** add listed issues that are missing from the native list as members, with their facts state. Use that union for progress, parking and awaiting-design.
- **Missing test:** the only empty-native case with a row uses an unissued one.
- **In scope:** the new progress rule is wrong.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · A chart sub-feature with an unreadable issue cell is dropped when the epic has an issue, so it can read completed (phase 1)

**p1-r2 (P1): a sub-feature with an unreadable issue cell disappears when the epic has an issue.** `triage/roadmap.py:218-240`
- `chart_unknown` is only added in the chart-without-issue branch (line 245).
- Epic #10 closed, native `{11: closed}`, chart row `S2 | TBD`: `completed`, with `unissued=()` and `unknown=()`.
- **Fix:** add `chart_unknown` to `unknown` in both branches.
- **In scope:** the new code computes the reason and then discards it.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · A chart with a malformed issue: reads as having no issue and can be completed while that issue is open (phase 1)

**p1-r3 (P1): a chart whose `issue:` is malformed reads as having no issue.** `triage/epics.py:193-196`
- `issue_ref` returns None and nothing is recorded.
- Chart with `issue: '10'` (also `TBD`, `team/product/10`), recorded closed, S1 closed, issue #10 open in the facts: `completed`, no problem shown.
- `fr epic child` reads `10` as #10 (`epic/intake.py:84-89`), so the two readers disagree.
- **Fix:** keep the bad reference as a problem from `chart_issue`, so the card is unknown and says why.
- **In scope:** this is new parsing.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · An unparsable or missing chart is not reported once an index carries its slug, and the card can read completed (phase 1)

**p1-r4 (P1): an unparsable or missing chart is not reported once an index carries its slug.** `triage/roadmap.py:199`
- The check runs only when `draft.issue is None`.
- Entry `chart: product:demo`, chart file `garbage`, index `demo` on closed #10 with #11 closed: `completed`, `unknown=()`, `problems=()`. A repo that was read but has no `demo` file gives the same result.
- R18 wants both said with the reason. An unparsable chart may also list unissued sub-features.
- **Fix:** run the check whenever `draft.chart` is set. An unparsable chart should make progress unknown. A missing one needs at least a reason on the initiative. The journal's exception covers only a whole unread branch.
- **In scope:** new code, R12 and R18.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · A sub-feature issued in the chart but null in a stale index counts as both issue and unissued, and blocks parking (phase 1)

**p1-r5 (P2): a sub-feature counts as both issued and unissued when index and chart differ in age.** `triage/epics.py:285-293`
- Index `S2: null`, chart `S2→#12`, native `{11, 12}`: #12 is a member and `unissued=('S2',)`.
- R11 counts it twice. With #11 and #12 both judged parked, the epic is not parked.
- **Fix:** merge rows by sub-feature id. An id is unissued only if no source gives it an issue.
- **In scope:** `listed` is new.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · read_charts takes uncommitted closed.yaml from the shared worktree as landed, and the (clone, tip) memo serves it stale (phase 1)

**p1-r6 (P1): uncommitted `closed.yaml` files are read as landed, and the memo then serves them stale.** `triage/charts.py:57-61`, through `epic/intake.py:162` and `epic/root.py:561-570`
- `landed()` calls `closed(root)`, which also reads the shared `fr` worktree. The memo key is only (clone, tip).
- Quiet placement, chart `demo` landed, uncommitted `epics/demo/closed.yaml` in the worktree: a new process reports `demo` closed.
- After the file is deleted, the same process still reports it closed. In the other order, a newly written record is not seen.
- An uncommitted malformed `closed.yaml` makes every chart of the repo unread.
- **Fix:** take the closed slugs from the view alone (`view.epic_closed()` with `parse_closed`, plus the archive under `repo`), for example through a landed-only option on `landed`. The (clone, tip) key is then correct.
- **Missing test:** the quiet test runs with a clean worktree.
- **In scope:** `read_charts` promises landed content only.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · A non-UTF-8 closed.yaml in the worktree raises UnicodeDecodeError out of read_charts and hides every repo (phase 1)

**p1-r7 (P2): one undecodable file stops the read of every repo.** `triage/charts.py:62`
- A worktree `closed.yaml` holding byte `\xff` raises `UnicodeDecodeError` from `path.read_text()`. `_read` does not catch it, so `read_charts` raises for the whole scope.
- **Fix:** p1-r6's fix removes this path. Otherwise convert the error to `EpicError` in `closed()`.
- **In scope:** R18 wants each failure said per repo.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · A missing clone or unresolved default ref is reported as "no remote, or none fetched", not with the real reason (phase 1)

**p1-r8 (P3): the reason given for an unread repo can be false.** `triage/charts.py:54-55`
- A checkout path that does not exist, or is a plain directory, gives "no fetched branch holds its charts (no remote, or none fetched)".
- `view_for` drops the reason `default_ref` returns. From reading, a git failure or two remotes with no default take the same path.
- **Fix:** when `view.ref is None`, report `default_ref(clone)[1]`, and check that the clone exists.
- **In scope:** R18 asks for the reason.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · Anchors are not unique: titles Same, Same, Same 2 give initiative-same-2 twice, which also mixes up shares (phase 1)

**p1-r9 (P1): two initiatives can get the same anchor.** `triage/roadmap.py:354-358`
- Titles `Same` (rank 1), `Same` (rank 2), `Same 2` (rank 3) give `initiative-same`, `initiative-same-2`, `initiative-same-2`.
- Links go to the wrong card. `shares` is keyed by anchor, so it also mixes up the two.
- **Fix:** keep a set of used anchors and raise the suffix until one is free. Key `holders` by position, not anchor.
- **Missing test:** only two equal titles are tested.
- **In scope:** new code.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · Publishing a chart swaps anchors between two same-named repos with equal slug and title (phase 1)

**p1-r10 (P2): publishing a chart can swap anchors between two repos with one name.** `triage/roadmap.py:351-358`
- `team/product` and `other/product` each have an unranked chart `demo` with the same title. Before publication, `other` holds `initiative-product-demo` and `team` holds `-2`. After `team`'s chart gets its issue and index, they swap.
- The sort key ties, so draft insertion order decides, and that order puts issues first.
- **Fix:** end the sort key with a stable identity, the chart's `(repo, slug)` before the issue. Better, put the owner in the anchor when a repo name is shared.
- **In scope:** the design says an anchor does not change on publication.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · A slug in two indexes, or an issue claimed by two charts through an index, still joins, against R2 and p1-join-rules (phase 1)

**p1-r11 (P2): a slug carried by two indexes still joins when the chart names one of the issues.** `triage/epics.py:206-228`
- Indexes `demo` on #10 and #20, chart `demo` names #10, entry `chart: product:demo`. The entry joins #10 and shows its native members, with the ambiguity only noted as a problem.
- R2 and the journal's `p1-join-rules` both say nothing joins, and the entry's members are unknown.
- The mirror case also joins: chart `other` names #10, index `demo` is on #10, chart `demo` has no issue. `demo` still joins #10 although two charts claim it.
- **Fix:** return None whenever `len(indexes) > 1`. In the index fallback, also refuse when another chart names that issue.
- **In scope:** the new resolver breaks its own rule.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · One failed view of a closed chart-ranked epic drops its index, and collect never reads that epic again (phase 1)

**p1-r12 (P1): one failed forge read permanently loses a closed epic ranked by chart.** `triage/epics.py:124-137`, with `triage/collect_epics.py:167-176`
- I ran four collects over a closed epic #10 ranked `chart: product:example`:

| Collect | Ranked epics passed on | `facts.epics` after |
|---|---|---|
| ok | `product#10` | #10 |
| `view_issue` fails once | `product#10` | empty |
| ok | none | empty |
| ok | none | empty |

- The slug resolves only through the previous facts, and the failed read removed the index from them. An `epic:` entry is passed on every time, so it recovers.
- **Fix:** keep the previous index of a ranked epic whose view failed, while its state stays unknown. Or also resolve through the charts that were read.
- **Missing test:** only a single successful collect is covered.
- **In scope:** R20 asks for the same reading as `epic`, also once closed.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · A group whose only id is a tracked epic no longer places that epic's issue, so check newly reports it unplaced (phase 1)

**p1-r13 (P2): an existing group whose only id is an epic now leaves that epic unplaced.** `triage/epics.py:250-257`, `:312-333`, `triage/check.py:514-521`
- Entry `ids: [product#10]`, #10 open with an index and children #11 and #12. `check` now lists `product#10` as unplaced. Resolved as a plain group, as before this change, #10 was placed.
- With an incomplete child list, `members` returns None, so #10, #11 and #12 are all unplaced.
- This changes the result for files with no new key.
- **Fix:** in `unplaced_issues`, always place a group's own `ids` as well as the native children.
- **Missing test:** the new check test asserts only that #11 and #12 are placed.
- **In scope:** a regression from the new resolver.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · The privacy text scan catches secret#10 but not the chart form secret:plan in comments and prose (phase 1)

**p1-r14 (P2): the privacy text scan does not recognise a chart reference.** `triage/privacy.py:380-396`
- With a public state repo and private `a/secret`, `guard_state` refuses `# epic: secret#10` in a YAML comment and `see epic: secret#10` in a `why`.
- It passes `# chart: secret:plan` and `see chart: secret:plan`. The `chart` key itself is guarded correctly.
- **Fix:** let `repo_patterns` also match `name:<slug>` with no space after the colon, under the same public-name exception.
- **In scope:** R19 wants a chart's repo checked as an epic's is, and this change introduces the form.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · Shared-issue and part-of computation rescans and re-sorts everything for each card, which is quadratic (phase 1)

**p1-r15 (P2): finding shared issues is quadratic.** `triage/roadmap.py:363-377`
- Every card sorts and scans all held issues again, and `part_of` scans every native parent for every card.
- With 10 issues per entry: 70 entries 0.05 s, 140 entries 0.19 s, 280 entries 0.84 s.
- On the live scope (940 issues, 69 entries), sorting is about 0.08 s of a 0.10 s profiled run, repeated on each render and pass.
- **Fix:** sort the holders once and visit only issues with two or more. Build one child-to-parents map for `part_of`.
- **In scope:** new code, asymptotically worse than needed.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · assessed_at accepts an integer as a 1970 date, and a repeated id in a group is counted twice (phase 1)

**p1-r16 (P3): two malformed entries are accepted.** `triage/model.py`, `Feature`; `triage/roadmap.py:184-193`
- `assessed_at: 86400` loads as 1970-01-02, because the validator checks only strings and datetimes. **Fix:** refuse anything that is not a `date` or a `YYYY-MM-DD` string.
- `ids: [product#11, product#11]` gives two members, so R11 counts one issue twice. **Fix:** drop duplicates in `group()`.
- **In scope:** a new validator and a new count.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2027-01-01T23:24:22+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · An open issue listed only in an epic's index is now in Members.keys, so check counts it as placed, while actionable and counts read only native children: Next up omits it and the Issues table says 0 open (phase 1)

**p1-r17 (P2, confidence 0.9): an open issue listed only in the index now counts as placed, but no caller offers it as work.** `packages/fr/src/fr/triage/epics.py:349-351`

`members` now adds listed issues that are not native children to `keys`. `Members.actionable` and `Members.counts` still read only `native.children`. Existing entries without the new keys are affected.

Input: `epic: product#10`, #10 open, complete native list `{11: closed}`, index `S1→#11, S2→#12`, #12 open and trusted.

| | Before the fix | After the fix |
|---|---|---|
| `check` unplaced | #10, #12 | #10 |
| Next up | no row | no row |
| Issues table | `product#11`, `0 open` | `product#11, product#12`, `0 open` |

- **Impact:** `check` was the only one of these three that showed #12 as open work, and it no longer does. An empty native list with `S2→#12` behaves the same way. With `ids: [product#10]`, neither `check` nor Next up shows anything.
- **Second effect:** a listed issue that is not a native child now sets the row's tier and severity in Next up. With #11 open (tier 3, low) and a closed, listed #12 (tier 1, high), the row goes from `(3, low)` to `(1, high)`.
- **Fix:** either let `actionable` and `counts` use the facts' state for listed issues that are not native children, or keep `keys` to the native children. Roadmap builds its own union and does not need the wider `keys`.

<!-- fr:journal kind=review scope=plan id=p1-review created=2027-01-01T23:24:22+00:00 phase=1 -->
### p1-review · review · phase 1 review: 17 findings, all in scope, all fixed (phase 1)

Phase1Reviewer reviewed 2eed1618cc..6f2629d462 and raised 16 findings. Phase1FixCheck confirmed the 16 fixes and raised p1-r17, a defect of one fix. Phase1FixCheck2 confirmed that fix and raised nothing.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Index- or chart-listed issues missing from a complete native list are ignored: open work reads completed, awaiting-design or parked (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: A chart sub-feature with an unreadable issue cell is dropped when the epic has an issue, so it can read completed (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: A chart with a malformed issue: reads as having no issue and can be completed while that issue is open (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: An unparsable or missing chart is not reported once an index carries its slug, and the card can read completed (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: A sub-feature issued in the chart but null in a stale index counts as both issue and unissued, and blocks parking (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: read_charts takes uncommitted closed.yaml from the shared worktree as landed, and the (clone, tip) memo serves it stale (phase 1)

Fixed in 5f9928e99e with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: A non-UTF-8 closed.yaml in the worktree raises UnicodeDecodeError out of read_charts and hides every repo (phase 1)

Fixed in 5f9928e99e with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: A missing clone or unresolved default ref is reported as "no remote, or none fetched", not with the real reason (phase 1)

Fixed in 5f9928e99e with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: Anchors are not unique: titles Same, Same, Same 2 give initiative-same-2 twice, which also mixes up shares (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: Publishing a chart swaps anchors between two same-named repos with equal slug and title (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: A slug in two indexes, or an issue claimed by two charts through an index, still joins, against R2 and p1-join-rules (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: One failed view of a closed chart-ranked epic drops its index, and collect never reads that epic again (phase 1)

Fixed in d1d5ac6cdf with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: A group whose only id is a tracked epic no longer places that epic's issue, so check newly reports it unplaced (phase 1)

Fixed in d1d5ac6cdf with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: The privacy text scan catches secret#10 but not the chart form secret:plan in comments and prose (phase 1)

Fixed in ad7ec1dc96 with the failing input as a test; the fix check confirmed it. The scan matches the chart form `chart: <name>:<slug>` only, not every `name:word`, so a private repo called `api` does not block a push over ordinary prose.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: Shared-issue and part-of computation rescans and re-sorts everything for each card, which is quadratic (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: assessed_at accepts an integer as a 1970 date, and a repeated id in a group is counted twice (phase 1)

Fixed in 6f72aaaf77 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2027-01-01T23:24:22+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: An open issue listed only in an epic's index is now in Members.keys, so check counts it as placed, while actionable and counts read only native children: Next up omits it and the Issues table says 0 open (phase 1)

Fixed in c0f080ad0f with the failing input as a test; the fix check confirmed it. Membership stays the native children; Roadmap keeps its own union.

<!-- fr:journal kind=discovery scope=plan id=p2-t3-green-early created=2027-01-02T00:50:26+00:00 phase=2 -->
### p2-t3-green-early · discovery · Task 3's tests were green when written; the filter code came with the page in Task 1 (phase 2)

`roadmap_render` was written with its `DIMS`, `VIEWS` and the `fr:filtered` listener for the rank
groups in P2.T1.S2, so the Task 3 tests passed at once. Each was shown to catch its defect by a
planted one: a joined card carrying one source value, and a listener that never hides a rank.

<!-- fr:journal kind=decision scope=plan id=p2-next-up-startable created=2027-01-02T00:50:26+00:00 phase=2 -->
### p2-next-up-startable · decision · Next up sizes a ranked initiative by the issues it can start, not every member (phase 2)

`next_up` takes tier, size and severity from the open members the facts hold that nothing sets
apart, as `test_next_up_takes_tier_and_severity_from_the_native_children_only` requires, now that
an initiative's members include the issues its index lists. `Members.actionable`, `.counts`,
`.awaiting_design` and `charted` lost their last caller and were deleted.

<!-- fr:journal kind=decision scope=plan id=p2-card-layout created=2027-01-02T00:50:26+00:00 phase=2 -->
### p2-card-layout · decision · What the browser showed, and what changed for it (phase 2)

On the live scope (75 cards) a one-column card was tall and put its pill and counts at the far
right: a card now reads in two columns at 900px and wider (reasons left, evidence right), its
head running rank, title, progress, parking and counts in one line. The counts no longer repeat
"awaiting design", which the pill says; a section whose cards the filters all hide says so
(`data-f-empty`); a card whose epic issue is judged parked (tracking only) says that this never
parks it, since R10's rule was otherwise invisible; a card's notes read as sentences; a followed
card is outlined (`:target`). Each but the outline has a unit test that failed before it.

<!-- fr:journal kind=discovery scope=plan id=p2-live-counts created=2027-01-02T00:50:26+00:00 phase=2 -->
### p2-live-counts · discovery · On a copy of the live scope the page and an independent count agree (phase 2)

/tmp/rm-shots-p2/count.py counts from facts.json, judgements.yaml and origin/fr's charts without
fr's roadmap code: 75 initiatives, 37 ranked, 6 unranked, 32 completed, ties at ranks 1 (2),
2 (3), 3 (2) and 4 (2); the page says the same. Sizes from the same state, merge-base render to
this branch: overview.html 2,062,674 to 2,061,170 bytes, issues.html 2,285,283 to 2,205,982,
roadmap.html new at 975,276 (the other pages change by their nav link only). The live repo is
public (facts `visibility`), so the kept shots hold nothing to redact; the rest are the fixture.

<!-- fr:journal kind=discovery scope=plan id=p2-docs created=2027-01-02T00:50:26+00:00 phase=2 -->
### p2-docs · discovery · Every page the docs check named was edited, so no stamp file was needed (phase 2)

The skill (120 lines) and both mirrors, docs/explainers/fr-triage.md (a Roadmap section),
docs/epics.md (ranking a chart, assessed_at, parked), AGENTS.md, docs/explainers/fr-wave-driver.md
(the driver writes Roadmap) and docs/reference/cli.md (regenerated from `fr triage overview`'s
help) describe the change; `fr docs check --base origin/main` is clean. The last commit that
changes a page's markup is e544e8452b; later commits touch docs, a help text and a test only,
and the shots were taken after it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2027-01-02T00:50:26+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the filter bar's dimensions, views and rank-heading listener landed with the page in T1; T3 added only tests, so there was no code of its own to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2027-01-02T00:50:26+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

T4 is the scenario and the browser evidence; its product fixes (two-column cards, the none-shown line, the epic-parked line, sentence notes) each went in with a test, and nothing was left to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · Next up now offers epics whose child list or state was not read, with a tier and size from a partial list (phase 2)

**p2-r1 (P2, in): Next up now offers epics whose child list was not read, with a tier and size taken from a partial list.** `triage/views.py:958-975`
- Input: `epic: product#10`, `native.complete=False`, children `{11: open}`, trusted author. The old code gave no row; the new code gives one.
- The same happens with an unknown parent state, with no native read but an index row, and with a child in a repo that is not visible. The removed path refused that last case: "never show a partial group as complete".
- These entries use none of the new keys, and the row says nothing is unknown.
- **Fix:** skip an initiative with an epic issue whose `listed_in_full` is false or whose `epic_state` is unknown, or say on the row that the list is incomplete. Add a test for a partial list.
- In: the regression comes from the new `next_up`.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · A filter or search that matches only completed initiatives counts them but shows none: Completed stays closed with no hint (phase 2)

**p2-r2 (P2, in): a filter or search that matches only completed initiatives shows no card.** `triage/roadmap_render.py:90-102, 444-450`
- `roadmap.html#progress=completed` says "32 of 75" and shows none. Searching for "Cross-epic relationships and initiative overview" says "1 of 75" and shows none.
- Both open sections say "No initiative here matches the filters", while Completed stays closed with its full count of 32. Nothing says where the match is.
- **Fix:** in the page's `fr:filtered` listener, open Completed without storing that state while a filter or search is active and it holds a match, or show the match count on its summary.
- In: new page, new sections and new "none here" text.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · An epic in a repo whose name another scope repo shares links to, inspects and takes the parked note of the other repo's issue (phase 2)

**p2-r3 (P2, in): an epic in a repo whose name another scope repo shares links to the wrong issue.** `triage/roadmap_render.py:139-141, 271`
- Input: scope `team/product` and `other/product`, with an index on `other/product#10`. The card "TWIN" shows `product#10`, links to `github.com/team/product/issues/10`, and opens that issue in the inspector.
- It also says "Its epic issue is judged parked" from the judgement of `team/product#10`. Members are right, because they pass `m.key`.
- **Fix:** carry the epic's `EpicRelationships.key` on `Initiative`, and use it in `of`, `not_completed`, `parking`, the search text and the part-of fallback.
- In: new code, and R2 names this case.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · Next up's link puts a slug that only a chart file gave into overview.html when the ranking names the epic by issue and no index is held (phase 2)

**p2-r4 (P3, in): Overview can carry a slug that only a chart file gave.** `triage/render.py:870-871`, anchor from `triage/roadmap.py:_anchor_base`
- Input: the ranking has `epic: product#10`, no index for #10 is in the facts, and chart `hush-hush` names #10. Overview gets `href="roadmap.html#initiative-product-hush-hush"`.
- The spec's design says "Next up shows no name that only a chart file gave (R4)". The leak tests use only a chart with no issue.
- **Fix:** when neither the ranking nor an index gives the slug, link Next up to a number-based alias id on the card. Add that case to the leak test.
- In: the link is new.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · Next up's tier, size and severity changed for entries without new keys (15 of 34 live rows), unstated in the spec and docs (phase 2)

**p2-r5 (P3, in): Next up's tier, size and severity changed for entries without the new keys.** `triage/views.py:959, 971-976`
- They now come from the startable open members only, where a group used all its ids before.
- On the live copy, 15 of the 34 rows that remain changed. "Merge gate identity" went from tier 1, high to tier 2, med.
- The plan journal records the choice (`p2-next-up-startable`), but the test it cites asks only for native children. The spec and the docs say nothing.
- **Fix:** keep the old basis for groups, or state the new one in the spec and in `docs/explainers/fr-triage.md`, with a test for a group.
- In: behaviour changed by this diff.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · Parked issues' detail is escaped instead of rendered with inline, so code and bold marks show raw and references are not linked (phase 2)

**p2-r6 (P3, in): parked issues' detail shows raw markup.** `triage/roadmap_render.py:288`
- `detail` goes through `esc`. The inspector and Issues use `inline(j.detail, linker)`, and the skill says `detail` interprets code and bold.
- A detail with `` `x` `` or `**x**` shows the marks. On the live page, the #1879 detail leaves `#2080` and `#2097` unlinked, while `why` links such references.
- **Fix:** `inline(j.detail, self.linker)`.
- In: new code.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · Roadmap search does not find the issue titles its cards show (phase 2)

**p2-r7 (P3, in): search misses the issue titles a card shows.** `triage/roadmap_render.py:166-171`
- `roadmap-lifecycle` and `gate:devops stops only` are visible on live cards, yet each gives "Nothing matches: 0 of 75". `super-fr#2316` finds its card.
- **Fix:** add the members' titles to `search`.
- In: R15 asks for search as on the other pages, and Issues searches titles.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · Docs, AGENTS.md, the fr-triage skill and code docs omit Roadmap from the filter bar or page writes, and fr-wayfinding quotes the removed "epic not collected" (phase 2)

**p2-r8 (P3, in): several texts are no longer true.**
- Three places still say the filter bar belongs to "Issues, Overview and Origins": `docs/explainers/fr-triage.md:157`, `AGENTS.md:305` and the fr-triage skill at line 52, with its mirrors. The explainer also omits Roadmap's filters and its two built-in views.
- `plugins/super-fr/skills/fr-wayfinding/SKILL.md:117` and its mirrors still quote `epic not collected`, which no page prints now.
- Code docs: `filters.py:1, 910`, `triage_cmd.py:7` and `wave_driver_execute.py:598`.
- **Fix:** name Roadmap in each, and use `child list not collected` in the wayfinding skill.
- In: this change made them false.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · roadmap_render duplicates render.plural and spells plurals out by hand again (phase 2)

**p2-r9 (P3, in): duplicated plural helper.** `triage/roadmap_render.py:118`
- `_plural` repeats `render.plural` (`render.py:343`), and `counts` and `not_completed` spell the plural out by hand again.
- **Fix:** move `plural` to `components.py` and use it in all of them.
- In: P2.T1.S3 asks for no second copy.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=out -->
### p2-r10 · finding [open] (reviewer: out of scope) · At 390px the top bar cuts off the current page's link, because BAR_SCRIPT scrolls too little (phase 2)

**p2-r10 (P3, out): at 390px the top bar cuts off the current page's link.** `triage/shell.py:199-206`
- Roadmap shows as "Roadma". On Issues the current link is wholly out of view (left edge 331px, bar ends at 303px). With scripts off, Roadmap's link is whole.
- [INFERENCE] The script measures before the embedded fonts are laid out: it scrolled 6px where 77px was possible.
- **Fix:** run it again on `document.fonts.ready`.
- Out: this diff does not touch `BAR_SCRIPT`.

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2027-01-02T01:41:53+00:00 phase=2 state=open review_scope=out -->
### p2-r11 · finding [open] (reviewer: out of scope) · A chart whose git object is missing reads as "there is no chart", because ArtifactView drops missing blobs silently (phase 2)

**p2-r11 (P3, out): a chart whose git object is missing reads as "there is no chart".** `artifacts/view.py:351`
- I deleted the blob of `draft.md` in the fixture clone. The card says "there is no chart draft in example-org/widgets", and no page note mentions it. R18 forbids that reading. A blobless clone used offline could probably hit this too.
- **Fix:** in `ArtifactView.files`, raise when a path that `ls-tree` listed comes back `missing`.
- Out: the reader is older and shared with `fr epic`.

<!-- fr:journal kind=review scope=plan id=p2-review created=2027-01-02T01:41:53+00:00 phase=2 -->
### p2-review · review · phase 2 review: 11 findings, 9 in scope and fixed, 2 out of scope (phase 2)

Phase2Reviewer reviewed c0f080ad0f..5be630d6c9, rendered the live scope and the fixture itself and drove them in a browser; it raised 11 findings. Phase2FixCheck confirmed the nine fixes, drove the filter and the closed section again, and raised nothing. Two findings are in code this change does not touch.

<!-- fr:journal kind=decision scope=plan id=p2-next-up-basis created=2027-01-02T01:41:53+00:00 phase=2 -->
### p2-next-up-basis · decision · Next up weighs a group by all its ids and an epic by its native children, as before (phase 2)

Replaces p2-next-up-startable (finding p2-r5): the change of basis moved 15 of 34 live rows, which nobody asked for.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: Next up now offers epics whose child list or state was not read, with a tier and size from a partial list (phase 2)

Fixed in 70e296afa3 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: A filter or search that matches only completed initiatives counts them but shows none: Completed stays closed with no hint (phase 2)

Fixed in a07897d706 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: An epic in a repo whose name another scope repo shares links to, inspects and takes the parked note of the other repo's issue (phase 2)

Fixed in 8b7e67196f with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: Next up's link puts a slug that only a chart file gave into overview.html when the ranking names the epic by issue and no index is held (phase 2)

Fixed in 8b7e67196f with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: Next up's tier, size and severity changed for entries without new keys (15 of 34 live rows), unstated in the spec and docs (phase 2)

Fixed in 70e296afa3 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: Parked issues' detail is escaped instead of rendered with inline, so code and bold marks show raw and references are not linked (phase 2)

Fixed in 8a8998be76 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: Roadmap search does not find the issue titles its cards show (phase 2)

Fixed in 8a8998be76 with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: Docs, AGENTS.md, the fr-triage skill and code docs omit Roadmap from the filter bar or page writes, and fr-wayfinding quotes the removed "epic not collected" (phase 2)

Fixed in 49cf8af133: every list of pages and the quoted wording, the mirrors synced; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: roadmap_render duplicates render.plural and spells plurals out by hand again (phase 2)

Fixed in a098d936ee with the failing input as a test; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=open resolves=p2-r10 out_of_scope=true -->
### p2-r10-resolved · finding [out-of-scope] · resolves p2-r10: At 390px the top bar cuts off the current page's link, because BAR_SCRIPT scrolls too little (phase 2)

BAR_SCRIPT of the shared shell (S1) measures before the embedded fonts are laid out. Every page has it, Issues worse than Roadmap, and this change does not touch the script.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2027-01-02T01:41:53+00:00 phase=2 state=open resolves=p2-r11 out_of_scope=true -->
### p2-r11-resolved · finding [out-of-scope] · resolves p2-r11: A chart whose git object is missing reads as "there is no chart", because ArtifactView drops missing blobs silently (phase 2)

ArtifactView.files drops a blob git reports missing. The reader is older and shared with fr epic; it needs a damaged or blobless clone. Its fix belongs in the view, for all its readers.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · Roadmap shows no skew banner and no facts warnings, so a skipped repo's epics and a cut issue list read as absent

**l-errors-r1 (P1, confidence 0.95): Roadmap says nothing when a repo was skipped or the issue list was cut.** `packages/fr/src/fr/triage/roadmap_render.py:455-476`
- `render_roadmap` passes `page_shell` no `banner`, and its notes are only `[*_notes(charts), *notes]`. `write_overview` passes no `notes` (`packages/fr/src/fr/commands/triage_cmd.py:1550`).
- Input: scope `team/product` and `team/other`, with `team/other` in `facts.skipped` and an issue-list `Truncation` in `facts.warnings`. Overview and Issues both show "This page is not the whole truth", the skip reason and "returned exactly its limit". Roadmap shows none of them.
- A skipped repo's facts hold no epics, so its unranked published epics vanish from Roadmap with no sign. Their absence reads as "no such epic".
- This is also a regression. The ranked features used to sit on Issues, under that banner.
- **Fix:** pass `banner=skew_banner(facts)`, and put the `facts.warnings` lines that `render._masthead` builds before the other notes. Test with a skipped repo and a truncated list.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · A published epic whose chart branch was not read still reads completed, or "Not completed", instead of unknown; this contradicts the shape file

**l-errors-r2 (P2, confidence 0.8): a published epic whose chart branch was not read still gets a definite progress.** `packages/fr/src/fr/triage/roadmap.py:227-230`
- The unread reason goes to `notes`, which never affects progress. An unparsable chart file goes to `unknown` (line 232). Both mean that the chart was not read.
- False "completed": epic #10 is closed, its native list is `{11: closed}`, its index is `S1→#11`, and the landed chart also lists S2 with no issue.
  - Chart read: `open`.
  - Chart unparsable: `unknown`.
  - Branch unread: `completed`, under "Nothing of these is open or unknown."
- False "not completed": the index has `S2: null` and the chart is recorded closed.
  - Chart read: `completed`.
  - Branch unread: `open`, with "Not completed: 1 sub-feature has no issue yet."
- The shape file says `unknown = anything not read or not known, with its reason on the card`, which the diff contradicts here.
- The journal decision `p1-progress-order` chose this because "the index lists its sub-features". These inputs show the index cannot settle R12 alone, since it can be stale and does not record closure.
- **Fix:** when the branch is unread and the result would depend on the chart (it would be completed, or only sub-features with no issue hold it open), add the reason to `unknown`. An epic with an open issue can keep the note. If the decision stands, correct the shape file and both card sentences.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · collect silently never reads a closed epic ranked by its chart when the previous facts lack its index, so its card stays unknown for good

**l-errors-r3 (P2, confidence 0.9): a closed epic ranked by its chart is never collected if the previous facts lack its index, and nothing says so.** `packages/fr/src/fr/triage/epics.py:93-102`
- `ranked_epics` resolves a chart only through the previous `facts.epics`, and silently adds nothing when that fails. `_previous_facts` returns None for a missing, unreadable or other-scope `facts.json`, so a new host or a deleted file triggers this. So does ranking an epic that closed before it was ever collected.
- Input: no `facts.json`, closed #10 with an `example` index and closed child #11, neither of them judged. I ran three collects for each entry:

| Entry | Roadmap after three collects |
|---|---|
| `epic: product#10` | `completed` |
| `chart: product:example` | `unknown`: "the state of product#10 was not collected", "the child list of product#10 was not read" |

- It does not recover, yet the page footer says to re-run `fr triage collect`. R20 asks for the same reading as `epic`, also once closed.
- This differs from p1-r12, whose fix only keeps an index that the previous facts already held.
- **Fix:** also resolve through the landed charts, where the chart file names #10. At the least, have collect warn for each `chart` entry it could not resolve, naming the remedy (judge the epic's issue, or rank it by `epic`).

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · A card says only "not collected" and drops the recorded reason (404, rate limit, skipped repo) held in facts.unviewed and facts.skipped

**l-errors-r4 (P3, confidence 0.9): a card drops the recorded reason an issue could not be read.** `packages/fr/src/fr/triage/roadmap.py:202`
- `member` says only "not collected" or "its repo was not collected". The facts hold the cause in `facts.unviewed[].reason` and `facts.skipped[].reason`.
- Input: a group with `ids: [product#7]` and `Unviewed(key="product#7", reason="HTTP 404 deleted")`. The card says `product#7: not collected`, and the 404 is nowhere on the page. A deleted issue, a rate limit and a missing permission look the same, though each needs a different action. R13 asks the card to say what is unknown and why.
- **Fix:** look the key up in `facts.unviewed`, then its repo in `facts.skipped`, and append that reason. `check._unreachable_reason` already does this lookup.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · read_charts does not catch the FileNotFoundError of a deleted working directory, so Overview, Roadmap and Issues are all not written

**l-errors-r5 (P3, confidence 0.85): a working directory that no longer exists stops all three pages from being written.** `packages/fr/src/fr/triage/charts.py:76-81`
- `read_charts` catches `NotAClone` and `GitError` around `Checkout.here`. `Checkout.at` calls `Path.cwd()`, which raises `FileNotFoundError` in a deleted directory, such as a reaped worktree.
- I ran `write_overview` with its state directory elsewhere and the current directory removed. It raised `[Errno 2] No such file or directory` and wrote nothing. With `read_charts` stubbed out, the same call wrote the pages, because the neighbouring readers catch this error.
- **Fix:** catch `OSError` beside `GitError` there, so it becomes the existing "the clone this command runs in cannot be read" note.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · A chart file name that is not UTF-8 raises UnicodeEncodeError while Roadmap renders, so Overview, Roadmap and Issues are all not written

### l-security-r1 (P2, confidence 0.9): a chart file name that is not UTF-8 stops all three pages
`packages/fr/src/fr/triage/charts.py:60-62`, failing in `components.py:716` (`rev`)

- **Cause:** chart text is checked for UTF-8, but the slug comes straight from the git file name, decoded with `surrogateescape`. `_read` catches `UnicodeError`, but this error is raised later, while rendering.
- **Failing input:** a fetched default branch holding `docs/fr/epics/x\xff.md` with a valid chart inside. <!-- fr-paths-fallback -->
- **Result:** `read_charts` returns slug `'x\udcff'`, then `render_roadmap` raises `UnicodeEncodeError: 'utf-8' codec can't encode character '\udcff'`.
- **Impact:**
  - `write_overview` renders Roadmap before it writes any page, so none of the three is written.
  - `fr triage overview` catches only `TriageError`, so it ends in a traceback.
  - The driver catches the error, but its three pages stay stale while the file is there.
  - Anyone who can land a file on the chart branch can cause this. R18 wants a bad chart reported on the page.
- **Likely related:** [INFERENCE, from reading only] under quiet placement, an epic directory name containing a newline raises `KeyError` in `PlacementView._epic_files`, which `_read` does not catch either.
- **Fix:** in `_read`, check each slug against the slug grammar (`[a-z0-9]+(?:-[a-z0-9]+)*`). Move any other name to `unread` under a printable form (`ascii(slug)`) with the reason. Add `KeyError` handling, or fix `_epic_files`.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · The privacy text scan passes a private chart reference written in code marks, without a colon or with a quoted key, so it can reach a public state repo

### l-security-r2 (P2, confidence 0.8): the privacy scan passes a private chart reference in code marks or with a quoted key
`packages/fr/src/fr/triage/privacy.py:392`

- **Cause:** the pattern added for p1-r14 is `chart\s*:\s*["']?name:slug`. It needs a bare `chart`, a colon, and at most one plain quote. This is a gap in that fix, not the recorded choice to ignore `name:word` in prose, because each case below says `chart`.
- **Failing inputs:** I called `guard_state` with state repo `a/open` (public) and `a/secret` (private):

| Carried text | Result |
|---|---|
| `why`: ``after epic `secret#10` `` | refused |
| `why`: `after chart: secret:plan` | refused |
| `why`: ``after chart `secret:plan` `` | **passes** |
| `why`: ``after chart: `secret:plan` `` | **passes** |
| YAML comment: `# was {"rank": 2, "chart": "secret:plan"}` | **passes** |

- **Impact:** the private repo's name and chart slug go to a public state branch or export. Backticks are the normal markup in `why`, and the same scan does catch issue references in backticks. The `chart` key itself is guarded correctly.
- **Fix:** allow markup and quotes around the separator. This version matched every case above and `chart <code>secret:plan</code>`. It still ignored `see secret:plan in prose` and `api:foo`.

```suggestion
            alts.append(
                rf"chart(?:[\"'`]|</?code>|&quot;|\*\*|\s|:)*{re.escape(name)}:[a-z0-9][a-z0-9-]*"
            )
```

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · A ranked epic whose view fails the identity check (a transferred issue) keeps its old trusted index on every later collect

### l-security-r3 (P3, confidence 0.7): an index that fails the identity check is kept on every later collect
`packages/fr/src/fr/triage/collect_epics.py:263-265`

- **Cause:** the p1-r12 fix keeps the previous index whenever a ranked epic's view gave no state. `view_parent` returns `None` both for a temporary forge error and when `check_view_identity` refuses the issue. That function's own rule is "A transfer can redirect a single view. Never apply local index trust to it."
- **Failing input:** `widgets#10` is ranked and had a trusted index. The issue is then transferred, so its view returns a URL in `other/elsewhere`.
- **Result:** four collects in a row logged `cannot verify the epic issue identity`, and all four kept `o/widgets#10` in `epics`. Without `ranked_indexes`, as before this change, the result is empty.
- **Impact:**
  - The old index keeps supplying sub-features, chart joins and batch order warnings, and the author's trust is never checked again.
  - Entries that use the older `epic:` key are affected too.
  - It is limited to stale content that was once trusted: the new issue's text is never read, and order warnings do not schedule work.
- **Fix:** have `read_seen_parent` report an identity refusal separately from a failed read, and keep the index only for a failed read.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-triage.md:417-419 and epics.md:514-516 promise a note for unread charts, but an ordinary clone of a stealth repo is read as `repo` and shows no charts and no note

**l-docs-accuracy-r1 (P2, 0.85): a stealth repo's unread charts give no note.**
- **Pages:** `docs/explainers/fr-triage.md:417-419` says charts come from "the last fetched commit of the branch that holds them" and that a repo whose charts were not read "is a note at the top, never an empty list". `docs/epics.md:514-516` says the same.
- **Code:** `artifacts/paths.py:916-925` recognises stealth only from the workspace's `.fr-isolation` marker. In an ordinary clone of a stealth repo, `view_for` (`artifacts/view.py:743-750`) falls back to the `repo` placement and the product's default branch.
- **Input:** `charts._read` on a plain clone with no marker returned `charts={}`, `unread=None`. The page then shows a `chart branch` date, no note and no charts. An entry with `chart:` reads "there is no chart …".
- **Fix:** say in both places that under stealth the command must run in the stealth workspace, because an ordinary clone is read as `repo` and no note appears.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-triage.md:428-429 counts index-only issues as members while line 444 says an index never supplies membership; Roadmap uses the union, check and Next up only native children

**l-docs-accuracy-r2 (P2, 0.85): the page contradicts itself on what an epic index supplies.**
- **Page:** `docs/explainers/fr-triage.md:428-429` says membership comes from native children, "including children listed only in the epic index". Line 444 says an index "supplies order, not membership".
- **Code:** a Roadmap card takes the union of native children and the issues listed in the index or chart (`triage/roadmap.py:246`). `check` and Next up use native children only (`triage/epics.py:310`, `triage/views.py:963-967`).
- **Fix:** say that a Roadmap card also lists and counts the issues its index or chart names, while `check` and Next up use native children alone. Limit line 444 to those two.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-triage.md:420-422 says Next up offers any unparked ranked initiative with an open issue, but an epic whose only open issue is index-listed is not offered

**l-docs-accuracy-r3 (P3, 0.85): Next up does not offer every initiative the page says it does.**
- **Page:** `docs/explainers/fr-triage.md:420-422` says Next up offers ranked initiatives that are not parked "and have an open issue to start".
- **Input:** epic #10 has native children `{11: closed}` and its index also lists open #12. Roadmap shows "1 closed, 1 open", but Next up offers nothing (`triage/views.py:963-969`). `test_next_up_offers_no_epic_for_an_open_issue_only_its_index_lists` pins this.
- **Fix:** write "for an epic, an open native child".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · epics.md:498 says publishing a chart does not change its card, but until the next collect the card turns unknown and leaves Next up

**l-docs-accuracy-r4 (P3, 0.9): publishing a chart does change its card.**
- **Page:** `docs/epics.md:498` says "Publishing the chart changes neither the entry nor its card".
- **Input:** chart `demo` with S1 on open #11 shows `open`, "1 open". After its file names #10, and before a new collect, the card shows `unknown`, "child list not collected; listed: 1 open". Next up then drops it (`triage/roadmap.py:229-245`, `triage/views.py:964`).
- **Fix:** "changes neither the entry nor its card's address; run `fr triage collect` again, since until then the card's progress is unknown and it leaves Next up".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · fr-triage.md:415-417 omits that the epic issue must be closed, or an issueless chart recorded closed, before an initiative is completed

**l-docs-accuracy-r5 (P3, 0.8): the rule for "completed" is incomplete.**
- **Page:** `docs/explainers/fr-triage.md:415-417`.
- **Input:** a chart with no issue, whose only sub-feature's issue is closed, and which is not recorded closed. It meets every condition the page lists, yet its progress is `open` (`triage/roadmap.py:263-270`). The card says "its chart is not recorded closed".
- **Fix:** add that the epic's own issue must be closed, and that a chart with no issue must be recorded closed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · fr-triage.md:436-437 says all-parked open issues park an initiative, but unknown progress or a sub-feature with no issue prevents it

**l-docs-accuracy-r6 (P3, 0.9): the rule for parking by issues is too broad.**
- **Page:** `docs/explainers/fr-triage.md:436-437` says an initiative whose open issues are all judged `kind: parked` "is parked too".
- **Input:** S1 is on open, parked #11 and S2 has no issue. The initiative is not parked. Unknown progress blocks it as well (`triage/roadmap.py:292`).
- **Fix:** add "unless something of it is unknown or a sub-feature has no issue yet".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · epics.md:452-454 says awaiting design shows once ranked, but Roadmap shows it unranked too, and a chart-listed sub-feature also prevents it

**l-docs-accuracy-r7 (P3, 0.85): `awaiting design` no longer needs a ranking, and the chart file counts too.**
- **Page:** `docs/epics.md:452-454` says "Once you rank it, the board shows `awaiting design`".
- **Input 1:** an unranked open epic with an empty child list and an empty index already shows `awaiting-design` on Roadmap.
- **Input 2:** with the same index, a chart file that lists S1 with no issue makes it `open`, because `listed` reads the chart as well (`triage/epics.py:263-265`). The pages name only the index, at `docs/epics.md:453-454` and `:524-525` and at `docs/explainers/fr-triage.md:430-431`.
- **Fix:** "Roadmap shows `awaiting design`, ranked or not, while … neither its index nor its chart lists a sub-feature".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · fr-wave-driver.md:600, 1311 and 1339 say a quiet pass writes only Batches and Overview, but it also writes Roadmap and Issues

**l-docs-accuracy-r8 (P3, 0.85): a quiet pass writes more pages than the driver page says.**
- **Page:** `docs/explainers/fr-wave-driver.md:600-601`, `:1310-1312` and `:1337-1340` say a quiet pass writes only "the Batches and Overview pages".
- **Code:** that pass calls `write_overview` (`triage/wave_driver_execute.py:470, 633-635, 684-691`), which also writes `roadmap.html` and `issues.html` (`commands/triage_cmd.py:1555-1557`). The Issues omission is older. This change adds Roadmap and edits the paragraph just above `:1337` without correcting it.
- **Fix:** name Batches, Overview, Roadmap and Issues in all three places.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · fr-triage.md:810-811 sends fragments to each page's manifest.yaml, but Roadmap reads no manifest

**l-docs-accuracy-r9 (P3, 0.75): Roadmap has no manifest.**
- **Page:** `docs/explainers/fr-triage.md:810-811` sends hand-written analysis to "the fragments listed in each page's `manifest.yaml`".
- **Code:** Roadmap is registered with no fragment directory (`triage/components.py:90`), so a `roadmap/manifest.yaml` is never read. Batches was already an exception.
- **Fix:** "in each page's `manifest.yaml` (Roadmap and Batches take none)".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · shape.md says completed needs nothing without an issue, but the code allows unissued sub-features when the chart is recorded closed

**l-docs-accuracy-r10 (P3, 0.85): the shape file's completed rule contradicts the diff.**
- **Shape file:** `shape.md` says `completed = nothing open, nothing unknown, nothing without an issue, the epic issue or chart closed`.
- **Input:** epic #10 is closed, #11 is closed, S2 has no issue and the chart is recorded closed. The result is `completed`, because `triage/roadmap.py:266` allows `not built.unissued or closed`.
- **Fix:** "nothing without an issue unless the chart is recorded closed".

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · An open epic with no children and an empty index reads awaiting design, "no issue and no sub-feature", when its chart branch was not read, though the chart may list sub-features

**l-errors-r6 (P3, confidence 0.8): an open epic reads `awaiting design` although its charts were not read.** `packages/fr/src/fr/triage/roadmap.py:276-281`
- **Input:** epic #10 is open with no children and an empty index, as `--parent-only` publishes it. Its landed chart lists S1 and S2 with no issue.
- **Result:** with the chart read, the card says `open`, "2 sub-features with no issue yet". With the branch unread, it says `awaiting-design`, "no issue and no sub-feature", plus a note.
- **Why it matters:** the shape file calls anything unread that could change the answer `unknown`. `fr-triage.md:440` also rules out `awaiting design` when the chart lists a sub-feature.
- **Fix:** also add the reason to `unknown` when an open epic has no members and no listed sub-feature.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · Under the repo placement a chart whose git object cannot be read, or whose file name holds a newline, is dropped silently and reads as no chart

**l-errors-r7 (P3, confidence 0.85): under `repo`, a chart git cannot read is silently treated as absent.** `packages/fr/src/fr/placement/view.py:517-520`
- **Cause:** the fix reports a missing object only in `PlacementView`. The `repo` placement uses `ArtifactView.files`, where `_cat` drops such a path.
- **Input:** `gonechart.md` is in the tree at `origin/main` but its blob is missing. `read_charts` gives no reason and does not list it.
- **Result:** unranked, it appears nowhere on Roadmap. Ranked, its card says "there is no chart gonechart". A file named `a\nb.md` also vanishes, although `fr-triage.md:426` promises a note. R18 says neither may read as "no chart".
- **Fix:** have the `repo` chart read report listed paths that returned no text.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · In an org scope a mistyped repo in a ranked chart gets a warning to run collect in a clone of a repo that does not exist, instead of saying it names no repo of the scope

**l-errors-r8 (P3, confidence 0.75): in an org, a mistyped repo in `chart:` gets a warning that hides the cause.** `packages/fr/src/fr/commands/triage_cmd.py:752-763`
- **Input:** scope org `team`, entry `chart: "prodct:example"`.
- **Result:** the warning says "the charts of team/prodct were not read: no clone of it here" and advises running collect in a clone of `prodct`. That repo does not exist. After the collect, `now_known.resolve` already knows that "`prodct` names no repo of the scope".
- **Fix:** prefer the problems from `now_known.resolve(feature)`, and drop the clone advice when the repo is not in scope.

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-security-r4 · finding [open] (reviewer: in scope) · The privacy scan's gap after "chart" may be empty, so ordinary words such as "charter:foo" or "charts:foo" are refused when a private repo is named "er" or "s"

**l-security-r4 (P3, confidence 0.6): the privacy scan refuses ordinary words that start with "chart".** `packages/fr/src/fr/triage/privacy.py:370`
- **Cause:** the gap after `chart` may now be empty. Before the fix a colon was required.
- **Input:** with a private repo `a/er`, "the charter:foo" counts as a leak. With `a/s`, "charts:foo is" does too.
- **Impact:** the text is wrongly reported as naming a private repo. Only repos whose name completes such a word are affected.
- **Fix:** require at least one gap character (`*+` becomes `++`).

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2027-01-02T03:17:01+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · An open epic with no children and no published index, ranked by epic, still reads awaiting design with no reason when its repo's charts were not read, though the landed chart names it and lists sub-features; docs/epics.md now says such a parent is unknown

**l-errors-r9 (P3, confidence 0.6): an open, childless epic with no published index still reads `awaiting design` when its charts were not read.** `packages/fr/src/fr/triage/roadmap.py:276-283`
- **Input:** open issue #10 has a complete, empty child list and no entry in `facts.epics`. It is ranked by `epic: "product#10"`. The landed chart `demo` names #10 and lists S1 and S2.
- **Result:** with the charts read, it is `open` with S1 and S2. With them unread, it is `awaiting-design`, with no reason or note on the card.
- **Cause:** the new check runs only when `draft.chart` is set. Without an index, only the unread chart could link the two.
- **Why it matters:** this fix added "Where the charts were not read, it is unknown" to `docs/epics.md:529`, about any open parent, and that is false here. Only the note at the top of the page hints at the gap.
- **Fix:** apply the same rule when the epic has no known chart and its repo's charts were not read, or limit the sentence to epics with a published index.
- **Earlier decision:** the previous check left the closed version of this case unraised, because changing it affects every epic that never had a chart. Limiting the sentence is the smaller fix.

<!-- fr:journal kind=review scope=plan id=lens-review created=2027-01-02T03:17:01+00:00 -->
### lens-review · review · lens review: 23 findings over docs-accuracy, errors and security, all in scope, all fixed

LensDocs raised 10 findings, LensErrors 5, LensSecurity 3 over 2eed1618cc..94fc6a9f6a. LensFixCheck confirmed the 18 fixes and raised 4; LensFixCheck2 confirmed those and raised 1; LensFixCheck3 confirmed it and raised nothing.

<!-- fr:journal kind=decision scope=plan id=unread-branch-is-unknown created=2027-01-02T03:17:01+00:00 -->
### unread-branch-is-unknown · decision · A chart branch not read makes an epic unknown when only the chart could settle it

Replaces the exception of p1-progress-order (l-errors-r2, l-errors-r6): a published epic that would read completed, held open only by sub-features without an issue, or awaiting design is unknown with the reason; one with a known open issue stays open with a note. In an org scope, a hand run from one clone therefore shows other repos' finished epics as unknown, which the docs say.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: Roadmap shows no skew banner and no facts warnings, so a skipped repo's epics and a cut issue list read as absent

Fixed in 70f0127d0d; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: A published epic whose chart branch was not read still reads completed, or "Not completed", instead of unknown; this contradicts the shape file

Fixed in 70f0127d0d; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: collect silently never reads a closed epic ranked by its chart when the previous facts lack its index, so its card stays unknown for good

Fixed in bb41f918f9; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: A card says only "not collected" and drops the recorded reason (404, rate limit, skipped repo) held in facts.unviewed and facts.skipped

Fixed in 70f0127d0d; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: read_charts does not catch the FileNotFoundError of a deleted working directory, so Overview, Roadmap and Issues are all not written

Fixed in 3193acc0f1; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: A chart file name that is not UTF-8 raises UnicodeEncodeError while Roadmap renders, so Overview, Roadmap and Issues are all not written

Fixed in 3193acc0f1; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: The privacy text scan passes a private chart reference written in code marks, without a colon or with a quoted key, so it can reach a public state repo

Fixed in 5d06b0e502; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: A ranked epic whose view fails the identity check (a transferred issue) keeps its old trusted index on every later collect

Fixed in bb41f918f9; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-triage.md:417-419 and epics.md:514-516 promise a note for unread charts, but an ordinary clone of a stealth repo is read as `repo` and shows no charts and no note

Fixed in b9f2de4827; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-triage.md:428-429 counts index-only issues as members while line 444 says an index never supplies membership; Roadmap uses the union, check and Next up only native children

Fixed in b9f2de4827; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-triage.md:420-422 says Next up offers any unparked ranked initiative with an open issue, but an epic whose only open issue is index-listed is not offered

Fixed in b9f2de4827; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: epics.md:498 says publishing a chart does not change its card, but until the next collect the card turns unknown and leaves Next up

Fixed in b9f2de4827; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: fr-triage.md:415-417 omits that the epic issue must be closed, or an issueless chart recorded closed, before an initiative is completed

Fixed in b9f2de4827; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: fr-triage.md:436-437 says all-parked open issues park an initiative, but unknown progress or a sub-feature with no issue prevents it

Fixed in b9f2de4827; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: epics.md:452-454 says awaiting design shows once ranked, but Roadmap shows it unranked too, and a chart-listed sub-feature also prevents it

Fixed in b9f2de4827; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: fr-wave-driver.md:600, 1311 and 1339 say a quiet pass writes only Batches and Overview, but it also writes Roadmap and Issues

Fixed in b9f2de4827; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: fr-triage.md:810-811 sends fragments to each page's manifest.yaml, but Roadmap reads no manifest

Fixed in b9f2de4827; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-docs-accuracy-r10 -->
### l-docs-accuracy-r10-resolved · finding [fixed] · resolves l-docs-accuracy-r10: shape.md says completed needs nothing without an issue, but the code allows unissued sub-features when the chart is recorded closed

The shape file now states the closed-chart exception; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: An open epic with no children and an empty index reads awaiting design, "no issue and no sub-feature", when its chart branch was not read, though the chart may list sub-features

Fixed in a53fdaa976; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: Under the repo placement a chart whose git object cannot be read, or whose file name holds a newline, is dropped silently and reads as no chart

Fixed in 2140d15d6e; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: In an org scope a mistyped repo in a ranked chart gets a warning to run collect in a clone of a repo that does not exist, instead of saying it names no repo of the scope

Fixed in 3e3c0d2581; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-security-r4 -->
### l-security-r4-resolved · finding [fixed] · resolves l-security-r4: The privacy scan's gap after "chart" may be empty, so ordinary words such as "charter:foo" or "charts:foo" are refused when a private repo is named "er" or "s"

Fixed in d3e1744596; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2027-01-02T03:17:01+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: An open epic with no children and no published index, ranked by epic, still reads awaiting design with no reason when its repo's charts were not read, though the landed chart names it and lists sub-features; docs/epics.md now says such a parent is unknown

Fixed in d9c5a8e0bc; the fix check confirmed it.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved-2 created=2027-01-02T03:22:10+00:00 phase=2 state=open resolves=p2-r10 tracked_by=https://github.com/derio-net/super-fr/issues/2412 -->
### p2-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2412] · resolves p2-r10: At 390px the top bar cuts off the current page's link, because BAR_SCRIPT scrolls too little (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2412.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved-2 created=2027-01-02T03:22:10+00:00 phase=2 state=open resolves=p2-r11 tracked_by=https://github.com/derio-net/super-fr/issues/2413 -->
### p2-r11-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2413] · resolves p2-r11: A chart whose git object is missing reads as "there is no chart", because ArtifactView drops missing blobs silently (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2413.
