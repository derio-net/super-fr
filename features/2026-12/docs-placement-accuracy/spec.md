---
fr_schema: 4
---
# Docs placement accuracy: pages that say where things live, and a check that keeps them honest

This repo is quiet. Its artifacts live on the `fr` branch, its configuration on `fr-config`, and
the published site (the 37 pages `fr-config:.fr/docs.yaml` names) is read by people setting up
fr in their own repos. Several pages still give the `repo` layout as the only truth:
`docs/docs-currency.md` tells a reader to make `.fr/docs.yaml` and `git add` it before it says
the file lives on `fr-config` under quiet, and `docs/epics.md` says an epic lives at
`docs/fr/epics/<slug>.md` and moves to an archive, while under quiet and stealth it is
`epics/<slug>/epic.md` with `journal.md` and `closed.yaml` on the placement branch, which the page
explains only much later. This change audits every page, corrects the guidance, adds a check that
fails such advice in a quiet or stealth repo, and ships a stronger `docs-accuracy` lens.

Overlap: open PRs #2140 (epic relationships), #2141, #2144 and the unpushed wayfinding branch
also edit some of these pages; #2143 tracks inherited triage and wave-driver discrepancies that
are not about placement. This change does not claim #2143's items.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Every page `.fr/docs.yaml` names (37 when this was written) is read whole against the code for what it says about where configuration and artifacts live and how they get there: the opening and `tldr`, adoption and first-use steps, examples, diagrams and figures, lifecycle statements (create, archive, close-out, move), CI and fetch instructions, and statements in different sections of the page that contradict each other. |
| R2 | Each page gets one recorded disposition: no placement claims; true as written; or corrected, naming what changed. The dispositions are spec-journal discoveries, one per page, written with `fr journal add --scope spec` once the phase that audited the page has returned, and the PR body carries a coverage table of all pages with their findings and dispositions. |
| R3 | Every false or misleading placement statement found is corrected at its source, never in generated HTML, and never by changing behaviour to fit a page: a page's own prose and examples in its Markdown; a claim inside a generated section (the CLI tree of `docs/reference/cli.md`, the README tables) in the help string or skill description it is generated from, then regenerated with `scripts/sync-readme.py`, which changes help text only. First-use guidance leads with quiet, this repo's placement (where the file or artifact lives, which branch, how a change reaches it), then gives `repo` and stealth where they differ. A corrected page's `reviewed` stamp gets a note saying what changed. |
| R3a | Defaults are stated as the code has them: a repo with no settings reads as `repo`; `fr settings init` with no flag sets up quiet only on a fresh `origin` (no fr input on its default branch, no `fr` or `fr-config` branch yet) and writes product settings (`repo`) when there is no `origin`; `--repo` and `--quiet` choose explicitly; `--stealth <repo>@<branch>` writes a stealth target's settings on the tracking repo's `<branch>-config`; a repo that already holds fr artifacts or configuration moves with `fr placement move --to quiet`; stealth itself is always chosen per run, never by repo settings. |
| R4 | The two known cases are fixed at their first mention, not only later on the page: `docs/docs-currency.md`'s adoption steps say where `.fr/docs.yaml` lives under each placement and how it is changed there before any `git add`; `docs/epics.md` says where an epic, its journal and its closed record live under quiet and stealth and under `repo` before or where it first gives a path, and states the archive move only for `repo`. |
| R5 | `fr docs check` reports a new finding kind, `placement`, when the repo's placement is quiet or stealth and a page names a path below one of fr's `repo`-layout roots (`docs/fr/`, `docs/superpowers/`, `docs/acceptance/`; the root is followed by `/` or ends the path, and is not preceded by a letter, digit, `-`, `.`, `_` or `/`) in an unqualified unit. A unit is a paragraph, one list item (with its continuation lines), one table row, or a block quote. It is qualified when it, the paragraph that introduces its list or table, or a heading above it names a placement (`repo` in backticks or as "repo placement", quiet, stealth), the word placement, the configuration space or configuration branch, `fr-config`, `fr settings paths` or an `FR_*` variable that command prints. A fenced code block is qualified when the unit introducing it is, or when a comment line inside it (`#`, `//` or `<!-- -->`) carries a qualifier; other lines of a fence never qualify it. A root under which the product checkout tracks files is the repo's own content, not fr's, and is not reported. |
| R6 | The same finding is reported when a list, paragraph or fence tells the reader to `git add` or commit a `.fr/` configuration file and neither it nor its heading says which configuration space the file is in. |
| R7 | Under the `repo` placement the check reports no `placement` finding, since the `repo` layout is the truth there. Front matter and HTML comments outside fences are not read; they count as blank lines, so blocks split as in the source and every line number stays the source file's. No allowlist, baseline or per-line exemption file exists. |
| R8 | The `placement` finding runs in every mode `fr docs check` has (against a base and structure only), in the one evaluation `fr docs check`, the CI `docs-check` job and `deliver`'s derived `docs` witness share, and fails with exit 1. Its message names the page and line, the path, why it is wrong for this repo's placement, and both fixes: say which placement the path belongs to in that unit or its heading, or name where it lives under this placement (`fr settings paths` gives it). An unreadable placement is a usage or environment error (exit 2, or `deliver`'s refusal), never a crash and never a pass. |
| R9 | Focused regression tests cover each qualifying form (unit, introducing paragraph, heading, fence lead-in, comment line in a fence), each unqualified form (including an item beside a qualified sibling item, and a fence whose only placement word is in a command line), the configuration `git add` case, `repo` silence, stealth activity, path boundaries (`docs/fr-writer-trust.md`, `docs/acceptance.md`, `mydocs/fr/`), a tracked root, front matter and comments with line numbers, and an unreadable placement; a scenario exercises the check end to end in a quiet fixture repo. |
| R10 | fr ships a `docs-accuracy` lens (`plugins/super-fr/defaults/lenses/docs-accuracy.yaml`, with the wheel copy). Its brief has the reviewer read in full every page the change touches, not only the changed lines, and report statements in different sections of a page that contradict each other or the code (opening, adoption steps, examples, diagrams, lifecycle, CI and fetch), and path advice that holds under one placement only and does not say so, each with the page line and the code's file:line. |
| R11 | `fr lenses reset <id>` drops a repo's own definition of a shipped lens so the shipped text applies, keeping every other key of `.fr/lenses.yaml` and their order. It previews unless given `--yes`. Under `repo` it rewrites the file in the checkout for the operator to commit. Under quiet and stealth it fetches the configuration branch, builds the new file from that branch's fetched tip (never the local worktree), and proposes it through fr's configuration-change pull request; with no configuration branch it refuses and names how to create one. It refuses an id that fr does not ship or that the repo does not define, and says so. The file is re-rendered as YAML, so comments in it are not kept, and the preview says so; when no key remains it is written as an empty mapping. `lenses` stays exempt from the migration trigger: `reset` writes configuration, never a registered artifact. |
| R12 | During this run, at `deliver`, fr opens that configuration-change pull request for this repo (`fr lenses reset docs-accuracy --yes` from the workspace). The operator merges it only after a released fr carries the shipped lens: an older fr reads the path rule that requires `docs-accuracy` with no lens of that id and refuses. That condition is an `owed` spec-journal entry, filed as a tracked issue at `deliver`, and the product PR body and the report to the operator say so. |
| R13 | Every text that lists fr's shipped lenses or describes the docs check names the new lens and the new finding: the docs-currency and review-lenses guides, the CLI reference, the shipped `docs-currency` rule, the repo's `explainers-currency` rule, the skills and agents that list the shipped lenses (with their generated mirrors and the `agents` artifact kind's version), the `lenses` group's read-only wording, and the repo notes. The docs-currency guide and the change fragment say that an existing quiet or stealth repo with unqualified `repo`-layout advice on its pages fails `fr docs check` once it upgrades, on any pull request, until the pages are qualified. The bump is minor: a new check and verb, no CLI or schema break. |
| R14 | A page another open PR also changes is corrected here like any other; when this branch takes in `main` after such a PR merges, that PR's text is kept and corrected only where it gives placement advice R5 or R6 would flag. |

## Design

### The check (R5-R9)

A pure module `packages/fr/src/fr/docs/placement.py`: page text, placement and tracked paths in,
findings out. It blanks the front matter and every HTML comment outside a fence (each kept line
becomes empty, so line numbers are the source's), then walks the Markdown line by line, keeping
the heading chain, the introducing paragraph of the current list or table, and the current unit
(paragraph, list item with its indented continuation, table row, block quote, fence). The path
pattern is R5's, with its left and right boundaries; a root under which `tracked` holds a file is
skipped. R6 looks at the whole list, paragraph or fence for a `.fr/<name>` mention together with
`git add` or `commit`, qualified by that block or its heading. One finding per (page, line, path).

`fr.docs.load.load_config` already resolves the configuration space and turns its
`SettingsError` into `DocsEnvError`; it also hands back that space's placement, so nothing reads
it a second time outside that wrap. `load_pages` keeps the text it reads (`Page` gains a `text`
field the check reads; equality and output ignore it). `fr.docs.gate.evaluate` takes the
placement and, for `quiet` and `stealth`, adds the placement findings beside the structural ones,
so `fr docs check`, CI and `deliver`'s `docs_witness` gain it with no second call site.
`fr.docs.check.Finding` keeps its shape (`kind="placement"`, its docstring naming the new kind;
`paths` the named path, `message` the diagnostic with `<page>:<line>`); `fr.docs.render.findings_text`
prints it with the two fixes.

### The lens (R10-R12)

`docs-accuracy.yaml` beside the four shipped lenses, synced into the wheel by
`scripts/sync-defaults-data.py`; the shipped-defaults tripwire and the tests that count shipped
lenses expect five. `fr lenses reset` in `commands/lenses_cmd.py`, its config edit pure in
`fr/lenses/reset.py`: under `repo` it reads and rewrites the checkout file; under quiet and
stealth `fr.config.migrate.writer_for(root)` fetches, refuses when `exists()` is false, reads
`tip(space.tree_path("lenses.yaml"))`, and `propose(...)`s the result, the path `fr repos sync`
proposes a file by. The `lenses` group stays in `READ_ONLY_COMMANDS`; the module docstring, the
group help and the trigger's note say `reset` writes configuration only.

At `deliver` the run runs `uv run fr lenses reset docs-accuracy --yes` from the workspace and
records the merge-after-release condition as an `owed` spec-journal entry that `fr journal file`
files as a tracked issue.

### The pages (R1-R4, R13, R14)

Every page is read whole. Each audit phase returns one disposition per page, which the
orchestrator records with `fr journal add --scope spec --kind discovery` (R2). Corrections are
prose and examples; a false claim in a generated section is fixed in its help string (for example
`fr journal add`, `fr run cost`, `fr init scaffold` in `packages/fr/src/fr/commands/`) and the
tables regenerated by `scripts/sync-readme.py`, never hand-edited.

## Design shape

```diff
  packages/fr/src/fr/docs/
+   placement.py            # pure: page text + placement + tracked -> `placement` findings (R5-R7)
~   load.py                 # load_config hands back the placement; Page keeps its text (R8)
~   model.py                # Page.text
~   check.py                # Finding kind docstring: + placement
~   gate.py                 # evaluate(): placement findings beside the structural ones (R8)
~   render.py               # print the finding with both fixes (R8)
  packages/fr/src/fr/commands/
~   docs_cmd.py             # pass the placement through
~   lenses_cmd.py           # + `fr lenses reset <id> [--yes]`; read-only wording (R11)
~   journal_cmd.py, run_cmd.py, init_cmd.py ...   # help strings whose placement claims are false (R3)
  packages/fr/src/fr/lenses/
+   reset.py                # pure: drop one lens definition, keep the rest in order (R11)
~ packages/fr/src/fr/artifacts/trigger.py        # note: lenses reset writes configuration only
~ packages/fr/src/fr/run/evidence/derived.py     # docs_witness passes the placement (R8)
  plugins/super-fr/defaults/lenses/
+   docs-accuracy.yaml      # whole-page contradictions + placement claims (R10)
+ packages/fr/src/fr/defaults/lenses/docs-accuracy.yaml   # generated wheel copy
~ plugins/super-fr/agents/fr-{phase-executor,spec-reviewer}.md   # five shipped lenses
~ packages/fr/src/fr/agents/*.md, .claude/agents/fr-*.md          # generated; agents kind bump
~ packages/fr/src/fr/artifacts/registry.py, packages/fr/src/fr/agents/__init__.py  # version, sha, pin
~ packages/fr/src/fr/artifacts/agents_kind.py    # rerender hop in MIGRATIONS
~ plugins/super-fr/skills/{fr-brainstorming,fr-execute,fr-plan}/SKILL.md   # five shipped lenses
~ .opencode/skills/**, .opencode/agent/**, .hermes/skills/**, .opencode/instructions/**, .hermes/SOUL.d/**  # generated
~ plugins/super-fr/rules/docs-currency.md, .claude/rules/explainers-currency.md
~ README.md, docs/reference/cli.md (generated sections), AGENTS.md
  tests/unit/
+   test_docs_placement.py  # every R9 case
+   test_lenses_reset.py    # repo, quiet (fake writer, fetched tip), refusals
~   test_tripwire_shipped_defaults.py, test_lenses_resolve.py, test_lenses_cmd.py   # five lenses
~   test_docs_check.py      # evaluate with a placement; unreadable placement is exit 2
  tests/scenarios/
+   docs-check-placement-advice.sh      # quiet fixture end to end (R9)
+   lenses-reset-shipped.sh             # shipped lens listed, reset under repo (R11)
~ tests/integration/test_scenarios.py   # one test per new scenario
~ docs/**/*.md              # 37 pages audited; corrections where false (R1-R4, R13)
+ fr change add --bump minor   # fr: features/2026-12/docs-placement-accuracy/change.yaml (R13)
```

## Verification

strategy: candidate
gate: developer
- docs-check-placement-advice: candidate — scenario `tests/scenarios/docs-check-placement-advice.sh` runs the installed `fr docs check` in a quiet fixture: an unqualified page fails with the finding, the qualified forms pass, and the same page passes under `repo`.
- docs-accuracy-lens-shipped: candidate — scenario `tests/scenarios/lenses-reset-shipped.sh` lists the shipped lens and resets a repo replacement under `repo`; the quiet proposal is covered by unit tests with a fake configuration writer, since a scenario has no forge.
- docs-placement-first-use-guidance: none — the `placement` check over this repo's own pages (CI `docs-check` and `deliver`'s docs witness), the local site build (`scripts/build-site.py`) and a read of the rendered `guides/docs-currency.html` and `guides/epics.html` verify it before merge; nothing is deployed by this change.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-docs-placement-accuracy--placement | `derio-net/super-fr` | `2026-12-docs-placement-accuracy--placement` | — |
