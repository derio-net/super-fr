---
name: fr-audit
description: >
  Use when asked what a run or session cost, where the money went, whether a
  process change made the pipeline cheaper, or to compare runs before and after
  a change; when asked for an audit page or an architecture page of the fr
  pipeline; or when a PR body needs its usage table.
---

# fr-audit

**Announce at start:** "I'm using fr-audit to audit <runs or sessions>."

The numbers are not yours to compute. `fr usage` reads the harness store, classifies tool calls and splits the harness's dollar figure. Your job is choosing what to compare and saying what it means. Never add a figure by hand, never price tokens, never write `0` for `—`.

## The engine

| Command | Does |
|---|---|
| `fr usage collect --run <id>` | every session a run cursor records, normalized into `$HOME/.cache/fr/usage/` |
| `fr usage collect --session <id> [--harness opencode\|hermes]` | one session (default harness: claude-code) |
| `fr usage report --run <id> [--run <id>…] --format table` | per model, activity, sub-activity and step |
| `fr usage report --session <id>… --format html -o <file>` | the same as one self-contained page |
| `fr usage compare --before <date\|timestamp\|run> --after <date\|timestamp\|run>` | two sets of runs from the committed usage files, cursors and plan journals: phases, turns, main and subagent cache-read and output, cost (and how many runs were priced), review findings per phase, re-opened findings; per-run rows plus per-set medians and `n`; `--steps` adds the main session's per-step turns, tokens, cost and $/turn |

`collect` and `report` read a run cursor and the harness store and write only under
the cache; `report` reads live any session not collected yet, or collected without a price. `compare` reads committed
files and writes nothing. Pass `--repo <path>` when the cursor lives in another checkout.

## Choosing what to compare

- **One run:** `--run <id>`. The step table shows which pipeline step spent what.
- **Before and after a process change:** `fr usage compare --before <cutoff> --after
  <cutoff>` (ISO date or timestamp, split on each run's `started`; or a run id). It
  reads the committed files, prints `—` for what a run never recorded. Quote command
  and output with `n` and the priced count; say "inconclusive" when the sets are thin
  or confounded (model change, unpriced, pre-split runs).
- **A sample:** name the sessions and report them together; pooled shares weight each
  session by its dollars.

A session another host ran comes back `unavailable` and renders `—`: an absence, not a
cheap session. Never drop it from the comparison silently or count it as zero.

## Reading the split

- **Dollars are the harness's.** Each model's harness figure is divided over that
  model's messages by price-weighted tokens with fixed ratios (input 1, cache write
  1.25 for 5 min / 2 for 1 h, cache read 0.1, output 5). The split always sums back to
  the harness total. What no message carries lands in `other / unattributed`.
- **Activities.** *paperwork* is fr's own bookkeeping: specs, plans, journals, run
  cursors, the acceptance matrix, their checks, and learning the CLI (`--help`).
  *implementation* is code read, code written and verification (tests, lint). *other*
  is version control, orchestration, chores and narration (a message with no tool call).
- **Context carry vs generation.** Most of a long session's dollars are cache reads,
  the whole context re-read on every turn. The context carried is the multiplier: a
  turn late in a long session costs far more than the same turn early. Output is
  the small part.
- **Turns are the cost unit.** An extra round trip re-reads everything. A
  bookkeeping step that takes six turns costs six context re-reads, however little
  it writes. When paperwork looks expensive, count its turns before blaming its size:
  the report's `turns` columns do (By activity, By step). A turn is one assistant
  message, counted once for each activity its tool calls touched, so activity turns
  can sum past the message count; step turns cannot.
- **Coarse sessions.** A `coarse attribution` note means the harness keeps one token count
  per message (Hermes): token-weighted split. State that caveat when comparing.
- **source.** `exact` is the billed figure, `estimated` the harness's estimate, `none` no
  figure. Carry it into any claim.

## Pages

Seven triage pages answer: "What do I do next?" (Overview), "What matters most, and why?" (Roadmap), "What is open, and how is it ranked?" (Issues), "What is running, and what needs me?" (Operations), "Where do defects come from?" (Origins), "What is the system?" (Architecture), "How did we get here?" (History). Every page but Roadmap and Operations takes hand-written analysis in fragments: renders rebuild sections, erasing hand edits.
**Audit page (measured).** `fr usage report --session <id>… --format html -o
$HOME/.cache/fr/usage/<name>.html`. Report the pooled shares and the per-session
range, name the sessions, and state what was unavailable.

**Architecture page (detailed).** The engine builds it: `fr triage architecture render --repo <owner/repo> [--checkout <clone>] [--now-ref <ref>]` writes `architecture.html` into the triage state directory (the usual `fr triage` scope options) and, when `subsystems.yaml` changed, one entry in `definitions/` there (below). Its sections are generated, so you never type a figure into it: the summary (lines then and now, and the share of lines at the now commit a subsystem's globs match), the subsystem cards with **Other** across the grid (its open issues by theme, `not judged` and `no theme` apart; the files no subsystem matches by directory, or `files not measured`), the size table with an Other row, **Definition changes**; your fragments stand where `manifest.yaml` places them, and a section it does not name follows its entries. The source line dates the forge facts, `code measured` (kept when the driver reuses a measurement), `definitions` (when the current definitions were recorded; `not recorded yet`, `unreadable` or `none`) and the render. You supply three inputs, all in the state directory:

- `subsystems.yaml`: a `subsystems:` list, each with `name`, `path` (globs; `*` spans `/`), `then_ref` (the git ref "then" is measured at) and `themes` (the judgement themes that place an open issue on it); an issue whose theme maps nowhere lands under *Other*. Lines: every line of every text file the globs match; binary files, symlinks and submodules are not counted, and a moved file moves its lines. Each commit is named; a figure not taken is `—`. Two subsystems with one name, or one named `Other`, are refused with the file's name. Other's "then" is measured only when every subsystem has the same `then_ref`.
- `architecture/<name>.html`: authored fragments (diagrams, narrative, inline SVG), using the page's tokens (`var(--accent)`, `var(--ink)`). Close every tag; self-closing only on void elements and SVG shapes. Refused, by name, with nothing written: `<script>`, `<style>`, `<link>`, `<iframe>`, `<object>`, `<embed>`, `<meta>`, `<base>`, `<form>`, `<html>`, `<head>`, `<body>`, a page-level `<title>` (`<svg><title>` is fine), `on*` attributes and `javascript:` or `data:text/html` URLs. That is all the check does, so a fragment must carry no untrusted text: HTML-escape any issue title or other outside text yourself.
- `architecture/manifest.yaml`: an ordered list of generated section names (`summary`, `subsystems`, `size-table`, `definition-changes`) and fragment file names. A listed file that does not exist is reported and shown on the page; a generated section you do not name is appended after your entries, with a note on the page; with no manifest every generated section shows. Give a fragment the date you wrote it, `{fragment: <file>, authored: YYYY-MM-DD}` (a fold group's member takes the same mapping): the page shows it above the fragment, and on this page a fragment without one says `Authorship date not recorded`. fr never guesses the date. (The timeline, waves, filings and origins now live on the history and origins pages respectively.)

**The definition record.** fr keeps `definitions/` in the state directory, one file per change of `subsystems.yaml`; order, comments and formatting are no change, except an order that gives a theme two subsystems list to the other one. The first holds the definitions alone, and needs no measurement; each later one holds, for each subsystem and Other, the files and lines of one commit under the old and the new definitions: what redefinition alone moved. Definition changes shows them newest first; the size table's Change compares two commits under today's definitions, so a redefinition is never growth. A render that cannot measure a later change records nothing and the page says the effect is not measured yet. A render never changes, remeasures or removes an entry. The record travels in the state ref and in `fr triage state export`; on a fetch the branch's copy wins, with a warning for each local entry it replaced, and a push by an older fr leaves the record out, so upgrade every host of a shared scope together.

**Measured versus projected is the rule.** The verb's sections are measurements. Everything
you author is the future state, design: for each step the spec changes, state the turns it removes
or adds and why, derive it from the measured figures, and label every such figure a projection
(in the fragment itself). A projection presented as a measurement is the defect this skill
exists to prevent. When the change ships, render again and put the measured figure beside the
projection; keep both.

Refresh the inputs first when you want a current page: `fr triage overview` stores a snapshot, and
`fr triage origins collect` plus the `fr-origins` skill provide the origins data. **Publishing
stays yours**: fr writes a file in the scope's state directory (`fr triage scope show` names it);
copy or host it wherever the operator publishes, after redacting any third-party identity it carries.

## Red flags

- A share quoted with no session list or no `source`.
- `—` turned into `0`, or an unavailable session left out of the denominator's story.
- A dollar figure computed from a list price. fr knows only ratios.
- A before/after claim from runs of different shape or harness, unstated.
- Session ids, paths or model names pasted into a public artifact unredacted.
