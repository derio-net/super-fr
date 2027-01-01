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
