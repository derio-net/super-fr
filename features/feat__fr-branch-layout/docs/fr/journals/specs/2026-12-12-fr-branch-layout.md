<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-fr-branch-layout

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-12T21:01:23+00:00 input=true -->
### brief · discovery · The operator's brief and issue #2000

Operator's brief, 2026-12-12:

Design the clean layout of the quiet `fr` branch: derio-net/super-fr#2000 (read it with `fr triage issue show derio-net/super-fr#2000`; its comments hold the operator's decisions and the open questions). Context: super-fr itself moved to placement quiet on 2026-12-11 and that cut-over is finished; #1996, merged today, made every reader find a moved run's spec, plan and journals through `fr.run.held`, as a stopgap. Operator's decisions so far: the final state has no `moved__...` directories; this pass converts super-fr's existing `fr` branch and makes `fr placement move` write the clean structure from the start, here and in client repos; it lands before any other repo moves to quiet and before S4 (#1952) starts. The design itself is the operator's: ask, do not assume. Consider these in the same design, because the layout decides them: #1994, #1995, #2007, #1986, and the cross-root lookup and moved-owner rules that #1996 added. Also relevant to trust in that branch: #2006, #1954, #1971; say whether they belong here or stay separate. Constraints: every PR says "Part of #1934" and never uses a closing keyword on #1934; the wave driver and the merge queue stay stopped, so never start them or run `fr triage queue add`; the operator merges PRs by hand; never run `fr ops trust`, `fr ops attest` or `fr ops prove`. Other sessions may fix smaller quiet bugs in parallel, so keep this work to the layout.

derio-net/super-fr#2000, as read on 2026-12-12:

fr branch: make the layout intuitive (moved__ directories, one feature split in two)

Part of #1934.

The operator asked for another pass over the structure of the `fr` branch: they take issue with names like `features/moved__2026-12-09-quiet-cutover/` and want the layout to be much more intuitive. This issue records the request and what is there today. The design is still open and needs the operator's input (`/fr-brainstorming`).

## What is there today (2026-12-12, `fr` at ad20c4487)

- `features/` holds 610 directories in one flat list: 420 named `moved__…`, 151 `feat__…`, 35 `fix__…`, 4 others.
- `moved__` says how the directory was created (`fr placement move`), not what it holds. 248 of them are a dated spec slug and 163 are `moved__debug-…`, one directory for each old debug journal.
- One feature is often two directories. The move files a run's cursor, records and usage under its branch (`feat__x`) and its spec, plan, journals and acceptance rows under `moved__<spec slug>`. Of the 176 runs that name a spec, 175 have it in another directory.
- Finished and open features sit side by side. Only `merged.yaml` inside each tells them apart.
- A file sits deep: `features/<feature>/docs/fr/journals/plans/<slug>.md`, and `OWNER`, `BASE` and `HEADS` sit beside `docs/` with no explanation.

## Why it is more than looks

The split broke the cut-over's own DevOps gate twice, because readers look for a run's files beside its cursor:

- the gate found no plan for run `2026-12-07-cutover` (repaired by b3ca395cd);
- it found no spec, read the Test Plan as empty, and would have passed without its two live checks (repaired by ad20c4487).

`fr verification walk` also looks for a run only below the current branch's own feature directory.

## Questions for the pass

- What names a feature: its branch, its spec slug, or something the operator chooses?
- Should one feature always be one directory, with the split ones joined?
- Should open and finished features be separated, and should finished ones be grouped (by year, by epic)?
- Where do standalone debug journals go?
- Can the `docs/fr/…` nesting go, now that the branch holds nothing else?
- Is `ledger/` still needed as a separate tree beside a frozen feature?
- How do existing branches and repos already on quiet move to the new layout? This is an artifact-layout change, so it ships with its own migration.

comment by YiannisDermitzakis (MEMBER), 2026-12-12T19:22:03Z:
Operator's decision, 2026-12-12: this pass happens right after super-fr's own move and **before any other repo moves to quiet**. It converts super-fr's existing branch, and `fr placement move` then writes the clean layout from the start, here and in client repos. No `moved__…` directories in the final state.

super-fr's move is now finished (the DevOps gate of run `2026-12-07-cutover` closed out today).

Things from #1996 that this pass should settle rather than patch:

- Keep a run's spec, spec journal and acceptance rows beside the run. #1996 keeps only the plan and its journal there.
- 7 moved specs with gated rows have no single run that wrote them (4 have none, 3 have several: `2026-11-04-repo-feature-settings`, `2026-11-29-queue-overlap-authority`, `2026-11-29-run-state-ci-cost`). A walk of their rows can never count until each has an owner.
- The rule that finds the owner of a `moved__…` row (`moved_cursors`, `_moved_owner`) exists only for those directories and should go away with them.

comment by YiannisDermitzakis (MEMBER), 2026-12-12T20:47:44Z:
One more thing the new layout should settle: `fr closeout outcome --run` still refuses to record a new Test Plan outcome for a moved run, because the run's spec is in another feature root. `fr gate pass --walks owed` is the route until then. #1996 makes every reader find a moved run's spec, plan and journals (`fr.run.held`); once a run and its artifacts share one root again, that cross-root lookup can go.
