---
name: fr-wayfinding
description: >
  Chart an epic before writing feature specs: explore a design spanning independently
  deliverable subsystems, record real decisions, map dependencies and open questions,
  and hand off only ready children after chart review and landing.
---

# fr-wayfinding

Chart independent subsystems in one epic and journal, not specs, requirements, plans, acceptance rows, code or a run cursor; for one deliverable use `fr-brainstorming`. See the [epic guide](https://derio-net.github.io/super-fr/guides/epics.html).

## Open or resume

1. Enter `fr-isolation` first on a named chart branch, e.g. `fr isolation up --branch feat/chart-notifications`.
   Never reuse a blocked feature's workspace or session. Follow the exec bridge there; keep remote I/O and transcript-dependent decisions on the host.
2. Read `fr settings show --json`, `fr settings paths --shell` and `fr services`. Stop at a proposal if authority is missing or unclear.
   Under quiet/stealth authorize **each placement push** (create, journal appends, saves) first. `--offline` skips forge reads, not pushes. Never expose a stealth tracking location.
3. **New:** choose an unused undated slug. Run `fr epic create "$slug" --title "$title"` before recording input.
   Use the printed paths. Under `repo`, edit the live chart on this branch. Verify every journal commit: `added` can accompany `fr: not committed`.
   If pending, report the cause, fix it and commit the existing journal change under repo policy before proceeding. Never repeat the append.
   Under quiet/stealth, edit only the copy from `fr epic edit "$slug"` and persist it with `fr epic save "$slug"`.
   Never edit the placement tree or open an empty product PR. On stale save, set local edits aside, get a fresh copy and reconcile chart and journal before saving.
4. **Resume:** privately inspect the chart, `fr epic status "$slug" --offline`, `fr epic links "$slug" --offline` and `fr journal render --scope epic --slug "$slug"`.
   Refuse an archived or closed chart. Stop on unreadable state; a blank render alone does not establish an empty journal.
   Reconcile pending edits and interrupted writes before proceeding. Reuse existing input and rows; never recreate the chart.
5. **Selective commit on omp (`repo`):** `eval` is blocked at base even with `commit.draft(repo=…)`. Finish open operator gates there or stop; answers do not transfer.
   Keep the existing worktree (`fr isolation status --branch <branch>`) and untracked chart. Have the operator start a **new** session with
   `omp --cwd <worktree>`, not `--resume` (can restore base). Verify directory and branch; **Resume** the same slug as above.
   Never re-ask or re-append verified decisions. Review and explicitly select only intended chart edits; earlier edits may not be preselected.

Before exploration, record the operator's wording once, redacting secrets and third-party identities and paths. Use a private file, not the public brief.
**Before any append**, check the exact redacted body per guide. Stop on a line starting `<!-- fr:journal`, boundary blank lines, final newline, NUL or non-LF breaks. Never trim; pass data, not shell syntax:

```sh
brief=$(cat -- "$brief_file" && printf '.') || exit 1
fr journal add --scope epic --slug "$slug" --kind discovery --input \
  --id epic-input --title 'Epic input' --body="${brief%.}"
```

## Explore and record one choice at a time

Read the system, existing specs and decisions. Summarize the design in `Brief`, shared terms in `Vocabulary` and exclusions in `Non-goals`.
Use the scaffold's tables. Allocate stable positive ids from the chart **and its history**; never recycle removed ids.

| Table | Contents |
|-------|----------|
| Decisions | `D<n>`, current decision and the epic entry id in `Journal`. |
| Sub-features | `S<n>`, unique slug, existing same-repo issue if any (stealth: see below), prerequisites as S ids in `Needs`, independent outcome in `Builds`. |
| Open questions | `Q<n>`, one unresolved choice and affected S ids in `Blocks`. |
| Relationships | Optional, before `Non-goals`, at `fr_schema: 2` (`fr epic save` raises it; under `repo` set it). `L<n>`; Kind `part-of` (From empty, To `epic:<overview>`, one per chart), `needs` (a prerequisite in another chart) or `related` (a chart, child or same-repo issue; holds nothing); From empty or an S id; To `epic:<slug>[#S<n>]`, or for `related` an issue `#<n>` or `<owner>/<repo>#<n>` of this repo; a `Why`. A `needs` row binds only with an answered or imported `D<n>` in `Decision`, child to child; empty is a suggestion. |

**Stealth issue cells:** with a parent issue, checks run offline, where a needed child that has an issue is never proved delivered. Leave its `Issue` cell empty (its closed-out spec then proves it), or give the chart no parent and check online. Recover per the guide; never treat an unreadable issue as closed.
Keep `Needs` and binding rows acyclic. Related work, parents, overviews, waves and imports are not prerequisites. Record resolved Q ids in their decision or disposition entries. Save the blocking Q row and settle earlier writes before asking. Ask **one consequential question** interactively, with options,
tradeoffs and no preselection. On ambiguity, timeout, cancellation, relay or no observable answer, keep the Q open and say why.
Never infer intent or count a default, prior reply, publication approval or unverifiable exchange as observed proof.

For a fresh answer to this question in this session, **immediately**, before another question or journal append,
put the Q id and exact redacted question and answer in `exchange` and append with a new `decision_id`:

```sh
fr journal add --scope epic --slug "$slug" --kind decision \
  --id "$decision_id" --title 'Choose the delivery boundary' \
  --answered-by operator --body="$exchange"
```

fr checks only for an answered question since the latest disk entry. Verify yourself that it matches. On refusal keep the Q and stop.
**When fr cannot read answers**, keep the Q too. Hermes never can: record the exchange there as a `discovery`, without `--answered-by`.
Elsewhere a `recorded unverified` notice comes with an entry that says `decided_by=operator` and that fr could not verify it. As a `decision-orphan` it fails
every check, `--ready` and quiet/stealth save until superseded. Never clear that by adding its D row: append a `discovery` with its id and the notice,
then ask again in a session fr can read and supersede it. Never invent headers, reattribute an entry or use an unrelated answer.
Only after a verified match point the D row to the entry, remove the resolved Q and save. These writes are not atomic.

**Import:** render the source journal first, never this epic's own. Check the exact entry, its text, `decided_by` and any supersession.
Set `source` to its `<scope>:<slug>#<entry-id>` and `import_notes` to a faithful account, with any resolved Q id and who decided it, or that the source does not say.
fr accepts any existing entry: flag an agent's or unattributed choice for chart review, and keep its Q until the operator settles it. Never add `--answered-by`.

```sh
fr journal add --scope epic --slug "$slug" --kind decision \
  --id "$decision_id" --title 'Import the routing decision' \
  --imported "$source" --body="$import_notes"
```

Keep source labels when mapping nonstandard keys to new D ids. To replace or withdraw, use a fresh entry id and
`--supersedes "$previous_entry"` on the applicable decision command. Keep the D id; update its pointer and text (`withdrawn` for withdrawal).

**Recover before another question:** compare the chart, pending copy and journal by id and contents. A dangling pointer proves nothing. If the exact append landed, do not repeat it.
Repair the pointer only with verified provenance; if the append failed, retry only while the matching answer is still verifiable in this session's window. Otherwise park the Q for a fresh exchange. Treat an operator entry that no row names as unverified, as above. Never overwrite history.

## Stop offline; publish only with separate authority

Review chart and journal together for provenance, redaction, stable ids, child order and open questions. Keep raw journal text out of the brief.
Under `repo`, commit the chart alongside the journal commits for review under repo policy; else save the reviewed edit. Run `fr epic check "$slug" --offline` against the saved chart. Stop for review; report slug, decisions, open questions, order and refusals.

Publishing needs separate issue read/write authority and compatible tracking, git and issue policies; never render or publish under stealth. Recheck offline first. For new numbers use a named non-default branch and a committed chart (`repo`) or current saved chart (quiet). Abandoning a PR cannot undo creation. Keep the parent open. After any interruption inspect printed and saved numbers and forge state before another offer or preview. Never match by title or recreate uncertain issues.

**A parent before the split:** for a valid saved chart with no `S` row, no `issue:` and no `parent-unpublished` entry, offer to publish a tracking parent or keep the chart unpublished; after a decline offer again only when the operator asks.
Say that after collection `fr triage check` lists an open epic without a feature; that ranking it needs the operator's own judgement, and Roadmap shows it as awaiting design, ranked or not; that an overview or early exploration can stay a chart only; and that under quiet an unpublished chart is not private: anyone who reads the repository reads it on the `fr` branch.
Show `fr epic render "$slug"` and the preview `fr epic publish "$slug" --parent-only`. Only on explicit approval of the creation run it with `--yes`, which saves the number and the empty index, then `fr epic check "$slug"`. No answer publishes nothing.
On a decline append a `discovery` with id `parent-unpublished` (`-2` and on when taken) that states the choice, and stop. It covers the parent alone: once the chart has an `S` row the steps below are open again. On resume an `issue:` is the parent: never offer or create another. Publication implies no rank, readiness, batch or run.

**A chart with sub-features, or the refresh of a published parent:** the same parent gets the children, with their own preview and approval.
1. Show `fr epic render "$slug"` and the action preview `fr epic publish "$slug"`. Confirm creations, numbers, links and index changes explicitly with the operator.
2. Only then run `fr epic publish "$slug" --yes` and `fr epic check "$slug"` online.
3. Review the draft. Commit/save edits and repeat checks, render, preview and confirmation. `index-behind` names the saved chart the block still holds, or a related chart's changed number: a refresh is safe. Under `repo`, commit each version before publishing it. Any other mismatch is drift: stop and reconcile with the operator per the guide, preserving surrounding text. Never force a refresh. Restart at preview.

## Hand off eligible children

After review and landing, compare local chart and delivery evidence with the freshly fetched default or placement tip before each handoff.
On stale, divergent or uncertain evidence, stop and reconcile with the owner. In `Needs` order read `fr epic status "$slug"`; skip delivered, frozen or closed targets.
An empty Run cell misses pre-spec work: check active workspaces and pending cursors across branches by child issue and slug. Resume existing work; stop if unsure.
A request that names only an issue: `fr epic child <issue>` finds its S id, says it is no child, or refuses (exit 2: stop). Immediately before `fr-brainstorming` run `fr epic check "$slug" --ready "$child"` (its S id). For stealth with a parent add `--offline`; require sufficient local proof.
Stop on unknown issue state, blocking Q, open or unreadable need (in this chart or another) or any failure, even with other green checks. Never rewrite frozen specs.
Add `epic: <slug>#S<n>` to the new spec and cite implemented decisions as `epic:<slug>#D<n>`.

For board ranking, offer a Feature with the operator's rank, title, why and start and `epic: <repo-name>#N` (parent issue), not `ids`.
Native children give membership: an unavailable parent or child list reads **child list not collected** on Roadmap, not empty; an open epic with none, and no sub-feature in its index or chart, reads **awaiting design**. `Needs` come from the trusted index: without it the order is unknown, not free.
Without an authorized, supported handoff print the proposal only. Never create state, collect, schedule, dispatch or change batches. Neither a wave nor `after` proves readiness.

Inspired by [Matt Pocock's wayfinder](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/wayfinder/SKILL.md) ([MIT](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/LICENSE)); no upstream dependency.
