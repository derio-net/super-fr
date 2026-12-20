---
name: fr-wayfinding
description: >
  Chart an epic before writing feature specs: explore a design spanning independently
  deliverable subsystems, record real decisions, map dependencies and open questions,
  and hand off only ready children after chart review and landing.
---

# fr-wayfinding

An epic is a decision index for a design too big for one feature, not a feature run.
Write one chart and its decision journal. Do not write a spec, requirements, a plan,
acceptance rows, code or a run cursor while charting. For one deliverable, use
`fr-brainstorming` instead. The [epic guide](https://derio-net.github.io/super-fr/guides/epics.html)
describes the chart format, placement and the publication commands.

## Enter isolation and open the chart

1. First use `fr-isolation` to enter or resume a workspace on a named chart branch,
   e.g. `fr isolation up --branch feat/chart-notifications`. Do not reuse a blocked
   feature's workspace or session. Read and edit in the workspace; run its commands
   through `fr isolation exec -- …` as described by `fr-isolation`.
2. Read `fr settings show --json`, `fr settings paths --shell` and `fr services` for
   placement, paths and repo policy. If required authority is absent or uncertain,
   stop at a proposal. Under quiet or stealth even *offline* charting can write the
   placement remote: obtain authority before `create`, `journal add` or `save`.
   `--offline` skips forge reads, not these pushes. Never expose the stealth tracking
   location in shared summaries or forge text.
3. For a new chart, choose an unused, undated slug and call
   `fr epic create "$slug" --title "$title"` before recording the brief. Use the actual
   chart and journal paths it reports. Under `repo`, edit the live file on the branch
   (not the archived file); `fr journal add --scope epic` commits its own entry.
   Under quiet/stealth, `create` commits and pushes the chart and journal scaffold to the
   placement branch. Edit only the copy printed by `fr epic edit "$slug"` and write it
   back with `fr epic save "$slug"`. Journal appends and chart saves land separately.
   Never edit the placement tree directly or open an empty product PR to carry a chart.
4. On resume, inspect the existing chart, `fr epic status "$slug" --offline` and
   `fr journal render --scope epic --slug "$slug"` in private. Refuse an archived chart
   under `repo` or a closed chart under quiet/stealth. Reconcile any pending edit copy
   and check refusals before proceeding. Reuse the existing input and chart rows,
   never `create` again, duplicate the input or reuse an id. A blank journal render
   does not establish that it is empty; check the journal and its read errors before
   appending. Treat an unreadable chart or journal as a stop.

Redact secrets and third-party identities and paths first, preserving the wording
of the operator's input otherwise. Keep the redacted input in a private scratch file,
not in the public brief. Record it once as the epic input, before exploration. Pass
text as data, never build a command by pasting text into shell syntax. For example,
with `brief_file` set to that file and `slug` set to the chart slug:

```sh
brief=$(cat -- "$brief_file" && printf '.') || exit 1
fr journal add --scope epic --slug "$slug" --kind discovery --input \
  --id epic-input --title 'Epic input' --body="${brief%.}"
```

The sentinel preserves trailing newlines in the shell argument. If an append is
interrupted, render the journal and check the id and contents before retrying.

## Explore, ask, record and chart

Read the current system and its existing specs and decisions. Identify shared terms,
what must be settled across subsystems, and what each subsystem can deliver by itself.
Keep `Brief` to a short summary in your own words, `Vocabulary` to shared terms, and
`Non-goals` to explicit exclusions. Use the scaffold's tables:

| Table | What to record |
|-------|----------------|
| `Decisions` | Stable `D<n>`, concise current decision, and the epic journal entry id in `Journal`. |
| `Sub-features` | Stable `S<n>`, unique slug, existing same-repo issue if any, required `Needs` as S ids, and one independently deliverable outcome in `Builds`. |
| `Open questions` | Stable `Q<n>`, concrete unresolved choice, and the S ids it `Blocks`. |

Use real prerequisites only, no cycles and no blanket dependency on a parent or a wave.
Related work is context, not a child or a dependency. Allocate from the ids already
used in the chart and its history; never recycle ids from removed questions. Record
resolved question ids in the corresponding journal entries (or a disposition entry
when parking history without a decision) so they remain traceable.

**One consequential question at a time.** Put the unresolved choice and its blocked
children in a Q row. Settle and save any preceding chart or journal work before asking.
Use your harness's interactive question mechanism and present options and tradeoffs,
with no preselected answer. If no readable question mechanism is available, a reply
from the operator may be real but not verifiable by fr; do not treat it as observed
proof. If there is no answer, it times out, is ambiguous, or comes via relay, leave the
Q open and report what is needed. A default, prior answer, inferred intent, or approval
to publish is not an answer to the design question.

On an actual fresh answer to *this* question in *this* session, immediately append the
exact question and answer, with redactions as needed, **before any other journal append
or another question**. Include the Q id and use a new journal id. With `exchange` holding
that text as data and `decision_id` the new id:

```sh
fr journal add --scope epic --slug "$slug" --kind decision \
  --id "$decision_id" --title 'Choose the delivery boundary' \
  --answered-by operator --body="$exchange"
```

fr checks for an answered question in the current session since the latest disk entry;
it does not match that answer to your written question and answer. You must make that
match yourself. A refusal means leave the Q and report the reason. An `advisory` or
`recorded unverified` notice can mean the entry landed, but is not observed proof:
report it as unverified, leave the Q blocking the affected children and stop. Never
invent a header, re-attribute the entry, or use a subsequent unrelated answer as proof.
After a verified, matching append, point the decision's D row to that journal id,
then remove its resolved Q row and save the chart. These writes are not atomic.

For an import, first render the source journal, check the exact entry and read its
actual text, including any supersession. With `source` set to the checked
`<scope>:<slug>#<entry-id>` and `import_notes` describing the copy faithfully:

```sh
fr journal add --scope epic --slug "$slug" --kind decision \
  --id "$decision_id" --title 'Import the routing decision' \
  --imported "$source" --body="$import_notes"
```

Never attach `--answered-by` to an import. Record the original labels when mapping
source keys outside `D<n>` to new chart ids; neither renumber existing chart ids nor
change frozen specs. For a replacement or withdrawal, use a new journal id and add
`--supersedes "$previous_entry"` to the applicable decision command above. Keep the D
id; change its text and journal pointer (text `withdrawn` for a withdrawal). If an
import settles an open Q, record its id as well.

**Recover before another question.** A dangling D pointer is not evidence that the
append happened. Inspect the chart, pending copy and journal: if the exact decision
landed, repair the pointer to that entry without appending or asking again. If it did
not, retain the Q and retry only if the matching answer is still verifiable in this
session's current window; otherwise park it for a fresh exchange. If an unverified
entry landed and cannot be verified from the original exchange, keep it in the log;
resolve the Q with a fresh matching answer in a readable session and append a
superseding entry before moving the row. Do not silently drop an orphan or overwrite
history. If a placement save refuses stale content, retain the local changes, obtain a
fresh edit copy, and reconcile against the current chart and journal before saving.

## Finish offline, publish only by separate authorization

Review the chart and journal together: decision provenance and stable ids, child order,
open questions, redaction and a short public brief that does not quote the raw journal.
Run `fr epic check "$slug" --offline`. Under `repo`, commit the chart on the chart branch
alongside the journal commits and review them together; seek approval to land through the
repo's normal policy. Under quiet or stealth, save the reviewed edit with `fr epic save`
and check the saved chart. Stop here for chart review: report the slug, decisions, open
questions, child order and any refusals. Offline completion does not authorize publication.

With separate authority for issue writes and reads, and only if tracking, placement and
repo git/issue policy allow it:

1. Recheck offline. Under `repo`, use the committed chart on a named non-default branch
   for new numbers; under quiet use a current saved chart on such a branch. Under
   stealth do not render or publish. If any condition is unknown, stop.
2. Run `fr epic publish "$slug"` without `--yes`. Review every proposed creation, saved
   number, link and index change and confirm those effects explicitly with the operator.
3. Only then run `fr epic publish "$slug" --yes`, then `fr epic check "$slug"` online.
   Issue creation is not undone by abandoning a PR. Keep the parent open; children,
   not the parent, are implementation units.
4. Review the published draft index and any proposed chart edits. Edit and commit/save
   the chart, recheck, and preview and confirm again before republishing the changes.
   Do not replace surrounding issue text. After an interruption inspect the printed and
   saved issue identities and current forge state before a new preview; never guess by
   title, recreate uncertain issues or bypass a drift refusal.

## Hand off eligible children, not the epic

After chart review and landing, read the landed chart and `fr epic status "$slug"`.
Check the target itself: skip delivered, frozen or closed work even if its prerequisites
pass. Resume an existing live spec, plan or run rather than duplicating it. Stop if
whether the target is delivered cannot be determined. In `Needs` order, recheck
`fr epic check "$slug" --ready "$child"` immediately before invoking `fr-brainstorming`
for an eligible child (where `child` is its S id). An open or unreadable need or a Q
that blocks the target stops handoff. If offline reads are required, use `--offline`
only where local evidence suffices; an issue whose state cannot be read is not ready.
The new spec gets `epic: <slug>#S<n>` and cites the implemented decisions as
`epic:<slug>#D<n>`. Never rewrite frozen specs.

If the operator wants to rank a published epic on the board, offer a Feature with their
rank, title, why and start and `epic: <repo-name>#N` (the parent issue), not explicit
`ids`. Keep this distinct from the spec's epic link. Use only a compatible, authorized
triage handoff that can read collected membership and the trusted index for `Needs`.
Native children can show membership but cannot supply `Needs`. Missing state or an
unavailable or untrusted index is **epic not collected**, not a known empty set. When
state, a trusted index or a supported interface is absent, just print the proposed
Feature. Do not create state, collect, schedule, dispatch or change batches. A wave
or explicit `after` never proves child readiness.

Inspired by [Matt Pocock's wayfinder](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/wayfinder/SKILL.md)
([MIT](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/LICENSE));
this workflow uses fr's own commands and has no upstream dependency.
