<!-- fr:journal-schema=6 -->
# Journal: 2026-12-docs-placement-accuracy

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-20T20:46:42+00:00 input=true -->
### operator-brief · discovery · Operator brief for the docs placement accuracy workstream

You own the operator-approved upstream super-fr documentation workstream, separately from all ongoing feature work. Claude Opus 5.5 only (anthropic/claude-opus-5-5); stop on unavailable model; no model fallbacks. Use fr-goal, through one reviewed draft PR. Already in your own fr-isolation dev worktree feat/docs-placement-accuracy on fetched b322354cc955; start that branch run there, no second workspace. Read required skills/rules. Send hc send t150 your identity, branch/base, any operator questions/blockers, and milestone reports only. No heartbeats. Use normal interactive operator gate; never substitute agent answers. Only fr-mandated child reviews/executors may launch, individually and only if exact Opus 5.5 preselected, otherwise flag blocker. No changes to settings. Operator agreed to ALL FOUR items: (1) Audit all 37 configured website pages against code for configuration/artifact placement truth, including openings, adoption steps, examples, diagrams, lifecycle, CI/fetch and contradictory statements across whole pages. Report coverage with specific findings/dispositions. (2) Correct misleading guidance throughout; lead with quiet for this repo, explain repo and stealth alternatives and accurate defaults where different. Specifically published guides/docs-currency.html says make .fr/docs.yaml and git add both before explaining fr-config; guides/epics.html asserts docs/fr/epics/<slug>.md and moving to archive universally, before quiet epics/<slug>/epic.md, journal.md and closed.yaml on fr are explained later. Fix first-use instructions, not just stamps. Pages build is working and docs-check read 37 pages from fr-config:.fr/docs.yaml. (3) Add durable automated placement-aware guard against unqualified legacy path advice, integrated with existing checks, actionable diagnostics and focused positive/negative regressions. Preserve legitimate placement-qualified examples, avoid a blunt blanket ban or hand-maintained baseline. (4) Strengthen canonical docs-accuracy review lens to check entire affected pages for contradictions across sections, not only changed hunks. Sync generated copies, test and verify per repo incl docs check, site build and actual rendered guidance. No editing generated HTML. Coordinate overlaps with #2140/t1dg (epics relationship), W2/t1ds (epics wayfinding), #2141/t1dh and #2144/t1fc; preserve their work on integration; #2143 tracks inherited triage docs, do not claim closure. No consumer repos, unrelated fixes, manual quiet commits, rollout, queue actions, approvals, merge, or changes to gates. Use uv run fr in workspace, devcontainer for tests, eval commit namespace for product, fr-mediated records only. Send exact SHA and evidence before deliver resolve. If questions need operator, notify t150 of terminal and verbatim choices. Do not send periodic updates.

<!-- fr:journal kind=decision scope=spec id=lens-home created=2026-12-20T20:46:42+00:00 decided_by=operator -->
### lens-home · decision · Ship docs-accuracy as a default lens and have fr propose dropping the fr-config override

Question 1, answer (b). The strengthened lens ships in plugins/super-fr/defaults/lenses/ in this PR, and fr also opens an fr-config-change pull request dropping this repo's replacement in fr-config:.fr/lenses.yaml (a second, fr-mediated PR). No fr command proposes a lens config change today, so the run adds `fr lenses reset <id>` (spec R11) and runs it at deliver (R12).

<!-- fr:journal kind=decision scope=spec id=guard-activation created=2026-12-20T20:46:42+00:00 decided_by=operator -->
### guard-activation · decision · A placement finding in the shipped fr docs check, active under quiet and stealth

Question 2, answer (a). A new finding kind in `fr docs check`, so CI docs-check and deliver's docs witness enforce it; silent under the repo placement, where docs/fr/... is true.

<!-- fr:journal kind=decision scope=spec id=verification-choice created=2026-12-20T20:46:42+00:00 decided_by=operator -->
### verification-choice · decision · Candidate walk with docs-check and lens scenarios, gate developer, no post-merge Test Plan

Question 3, answer (a). Strategy candidate with new scenarios; gate developer; no post-merge Test Plan; the rendered site is checked before merge with scripts/build-site.py.

<!-- fr:journal kind=decision scope=spec id=coverage-report created=2026-12-20T20:46:42+00:00 decided_by=operator -->
### coverage-report · decision · Per-page spec-journal discoveries plus a coverage table in this PR's body

Question 4, answer (a), for this PR only (the operator asked whether it meant this PR only; it does): one spec-journal discovery per page and a coverage table of all pages in the PR body.

<!-- fr:journal kind=decision scope=spec id=child-models created=2026-12-20T20:46:42+00:00 decided_by=operator -->
### child-models · decision · The operator rebinds the omp tiers to anthropic/claude-opus-5-5; each dispatch is checked first

Question 5, answer (a). The omp tier bindings were openai-codex models. The operator rebinds them; before every fr-mandated dispatch the orchestrator checks `fr run dispatch-model` and stops if it is not anthropic/claude-opus-5-5. The orchestrator changes no settings.

<!-- fr:journal kind=discovery scope=spec id=lens-merge-order created=2026-12-20T20:46:42+00:00 -->
### lens-merge-order · discovery · The fr-config change dropping the docs-accuracy override must merge only after a release carries the lens

fr.lenses.accumulate refuses a path rule that requires a lens the effective set lacks. fr-config:.fr/lenses.yaml requires docs-accuracy for every page path; once its definition is dropped, an fr that does not ship docs-accuracy (every release up to now) refuses the lens review of any docs change. The fr-config-change PR is therefore merged by the operator only after a release with the shipped lens (spec R12).

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-20T20:46:42+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · The placement check is a heuristic; its tests must fail when a qualifying or flagged form is misread

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-20T20:46:42+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · fr lenses reset and the docs check must refuse and report unreadable configuration, never pass silently

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The change fragment's path is the repo-placement path; in this quiet repo it belongs on fr

check: codebase
target: spec
evidence: Design shape `+ .changes/feat-docs-placement-accuracy.yaml`; scripts/check-change-fragment.py:21-27,296-317; scripts/changes.py:13-15; packages/fr/src/fr/commands/change_cmd.py:18
scope: the spec's own Design shape gives wrong placement advice for this change, the kind of mistake it sets out to fix
This repo is quiet. Under quiet, CI's change-fragment rule reads the `change-fragment` artifact from the feature root on `origin/fr`, which `fr change add --bump minor --summary …` writes. A product `.changes/` file is not counted, and the job prints the `fr change add` fix. Replace the `.changes/…` line in the Design shape with `fr change add --bump minor`, i.e. `features/2026-12/docs-placement-accuracy/change.yaml` on `fr`.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R3 misstates the `fr settings init` default it tells the pages to state "as the code has them"

check: codebase
target: spec
evidence: R3; packages/fr/src/fr/commands/settings_cmd.py:112-126,127-164; packages/fr/src/fr/settings/initialize.py:164-206
scope: R3 is this spec's own statement of the defaults every corrected page must follow
R3 says "`fr settings init` on a repo with an `origin` sets up quiet". With no flag, quiet is set up only on a fresh origin (`fresh_only=automatic`). If origin's default branch holds any fr input (settings, artifacts, a moved `.fr/` file), `fresh_origin` refuses and points to the placement move. Origin's `fr`/`fr-config` branches already existing also refuses. The command also has `--quiet` and `--stealth <repo>@<branch>`, which R3 leaves out next to "stealth is chosen per run". Restate R3 as the code has it: quiet on a fresh origin; an existing fr repo moves with `fr placement move --to quiet`; `--repo`/`--quiet`/`--stealth`; no origin gives `repo`.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A whole list or table is one block, so one qualifier anywhere in it exempts every other item

check: consistency
target: spec
evidence: R5 "block (paragraph, list, table, block quote)"; Design "splitting the body into blocks at blank lines"; docs/reference/cli.md:94-320 (one list), :153 ("quiet and stealth"), :155 (`docs/fr/journals/<slug>.md`)
scope: this decides what the new check can catch at all
The CLI tree in cli.md is one blank-line-free list of about 225 lines. Line 153 (`fr repos sync`, "under quiet and stealth") qualifies the whole list, so line 155's unqualified `docs/fr/journals/<slug>.md` is never flagged. Any long table or list on the 37 pages behaves the same way. One fix: take qualification per list item or table row (plus the lead-in paragraph and the heading chain), and keep R6's `.fr/` + `git add` co-occurrence at list level so docs-currency.md:38-40 is still caught. Add an R9 regression test with a qualified sibling item.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Nothing in the spec lets false placement claims in generated text be fixed at their source

check: consistency
target: spec
evidence: R3 "corrected in the page's Markdown source … never by changing behaviour"; Design "Corrections are prose and examples only; generated tables … regenerated by scripts/sync-readme.py"; docs/reference/cli.md:147,155,187; packages/fr/src/fr/commands/journal_cmd.py:297
scope: R1 audits cli.md, and the spec gives no way to correct what that audit finds there
The generated CLI tree says `fr journal add` appends to `docs/fr/journals/<slug>.md` and `fr run cost` reads `docs/fr/usage/<run>.yaml`. It also says `fr init scaffold` commits `.fr/profiles.yaml`. Under quiet each of these is repo-only. Their source is a Typer help string under packages/fr/src, which is neither "the page's Markdown source" nor "prose and examples". State that a claim in a generated section is fixed in its source (help string or skill description), then regenerated, and that this is a text change, not a behaviour change. Add those source files to the Design shape.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The Design's path match does not implement R5's "exists only under repo" and has no left boundary

check: consistency
target: spec
evidence: R5 (`docs/fr/`, `docs/superpowers/`, `docs/acceptance/`, "a path that exists only under repo"); Design "`docs/(fr|superpowers|acceptance)` not followed by a word character or a hyphen"; R7 (no allowlist)
scope: the check's matching rule is defined differently in two places of this spec
R5 names the three paths with a trailing slash. The Design's pattern also matches `docs/fr.`, `docs/acceptance.md`, or `docs/fr` at line end, and with no left boundary it matches inside `mydocs/fr/` or `site/docs/fr/`. The Design never checks R5's condition that the path "exists only under repo". A quiet consumer repo with its own unrelated `docs/acceptance/` tree would be failed, and R7 rules out any exemption. Make R5 and the Design agree on one grammar (left boundary, trailing `/` or not). Either skip a named path the product checkout tracks, or say in R5 why existence is not checked. Pin both in R9.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · R5 and the Design define a fenced block's qualification differently; comment stripping is unspecified

check: consistency
target: spec
evidence: R5 "takes the qualification of the block that introduces it, or of a comment inside it"; Design "whose qualification is its own or that of the block just before it" and "drops the front matter and every HTML comment"; R8 `<page>:<line>`; R9 "comment in a fence"
scope: the spec gives two rules for the same case, and R9's test depends on which one is built
R5 qualifies a fence only through a comment inside it. The Design qualifies a fence by anything in it: a `git fetch origin fr-config` command line would exempt a `docs/fr/…` line in the same fence. Neither says what a comment in a fence is (`#`, `//`, `<!-- -->`). The Design strips every HTML comment before parsing, which also removes one inside a fence that R5 would count. Say whether removed comments and front matter become blank lines (this changes block splitting) and that line numbers stay those of the source file, as R8's `<page>:<line>` needs.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The second placement read in evaluate() escapes the error handling; each page is also read twice

check: codebase
target: spec
evidence: Design "reads the placement once (config_space(root).placement …) and … reads each page's text"; packages/fr/src/fr/docs/load.py:33-42,95; packages/fr/src/fr/docs/gate.py:29-41; packages/fr/src/fr/run/evidence/derived.py:110-120; packages/fr/src/fr/commands/docs_cmd.py:57-58
scope: a new code path this change adds that can crash deliver instead of refusing; journaled lens errors-1 asks for this
`load_config` turns a `SettingsError` from `config_space` into `DocsEnvError`. A second `config_space(root)` call inside `evaluate` has no such wrap. `docs_cmd` catches only `DocsEnvError`, and `docs_witness` only that and `RunRefusal`, so an unreadable placement would crash `deliver` instead of exiting 2 or refusing. `load_pages` already reads every page's text (load.py:95), and the Design reads it again. Pass the placement from the space `load_config` resolved, or wrap the call as `DocsEnvError`. Keep the text `load_pages` read rather than reading again. Test the unreadable-placement case.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · `fr lenses reset` writes inside a group the migration trigger exempts because it "writes nothing"

check: codebase
target: spec
evidence: packages/fr/src/fr/artifacts/trigger.py:116,175-176; packages/fr/src/fr/commands/lenses_cmd.py:3,22; R11
scope: R11 adds the first writing verb to a group recorded as read-only
`lenses` is in `READ_ONLY_COMMANDS`, justified as "writes nothing: it reads `.fr/lenses.yaml` … and must run on a stale repo". The module docstring and the group's help also say read-only. The spec should say `reset` stays exempt and why: it writes no registered artifact, as `fr settings init` does (trigger.py:166-168). It should update those three texts and add them to the Design shape.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · Under quiet, reset builds the new file from the worktree but proposes it against the fetched tip

check: codebase
target: spec
evidence: Design "resolves … the repo config (fr.lenses.resolve) … renders the remaining config as YAML … writer_for(root).propose(...)"; packages/fr/src/fr/lenses/resolve.py:65-74; packages/fr/src/fr/config/change.py:426-458; packages/fr/src/fr/config/migrate.py:337-340,375-388; packages/fr/src/fr/commands/repos_cmd.py:113-114
scope: a correctness gap in the new verb's design
`fr.lenses.resolve.load_config` reads the fr-config worktree's file. `open_change` commits the given text as the whole file on the last fetched tip. If the worktree is behind `origin/fr-config`, the PR silently reverts every change made to `.fr/lenses.yaml` on the tip since then. Compute the remaining config from `writer.fetch()` then `writer.tip(tree_path)`, using `space.tree_path` for stealth's `<target>/.fr/` (as `repos_cmd._propose` fetches first). Refuse when no configuration branch exists. Say what happens to comments and key order: re-rendering as YAML drops them, while R11 promises to keep "every other key". Also say what is written when nothing remains.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R12's "merge only after a release carries the lens" is an untracked after-merge step, and a row cites it

check: consistency
target: spec
evidence: R12; journal lens-merge-order; acceptance.yaml row docs-accuracy-lens-shipped origin spec:…#R12; plugins/super-fr/skills/fr-brainstorming/SKILL.md:100-104
scope: the spec makes the run open a PR that must not merge until a later event, and nothing tracks it
The fr-config-change PR this run opens breaks lens review for every released fr if it merges early. The only safeguard is prose in the Requirements and the PR body, which nothing tracks after merge. An `ops.yaml` op would add ops-pre/ops-post gates, which the operator brief forbids ("no … changes to gates") and the verification-choice decision does not allow. So record it as an `owed` spec-journal entry or a filed issue that names the release condition, and say so in R12. R12 also directs the run, not the product, but the row docs-accuracy-lens-shipped cites it as an origin. A row states product behaviour, so drop R12 from the row's origins.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · The Design shape omits most of the files R13 and the lens change touch, including tests that will break

check: consistency
target: spec
evidence: R13; Design shape; tests/unit/test_lenses_resolve.py:22; tests/unit/test_lenses_cmd.py:52,63; plugins/super-fr/agents/fr-phase-executor.md:97; plugins/super-fr/agents/fr-spec-reviewer.md:160; plugins/super-fr/skills/fr-brainstorming/SKILL.md:119; fr-execute/SKILL.md:108; fr-plan/SKILL.md:95; packages/fr/src/fr/agents/__init__.py:31-34; packages/fr/src/fr/docs/check.py:19
scope: the shape is meant to draw what the Design and R13 change, and it leaves out large parts of it
R13 requires the generated mirrors and the `agents` kind's version bump. The shape has neither: `.opencode/skills`, `.opencode/agent`, `.hermes/skills`, `packages/fr/src/fr/agents/*.md`, `.claude/agents/fr-*.md`, the registry's `current_version`, `CANONICAL_SHA256`/`PINNED_AT_VERSION` and the rerender migration. It also omits README.md and docs/reference/cli.md (regenerated for `fr lenses reset`), AGENTS.md, trigger.py (s8), and the `Finding` kind docstring. Three existing tests pin exactly four shipped lenses and will fail with five: test_lenses_resolve.py:22, test_lenses_cmd.py:52 (`len(lines) == 4`) and :63. Add all of these.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The per-page spec-journal discoveries R2 needs have no step that can write them during the audit

check: codebase
target: spec
evidence: R2; decision coverage-report; plugins/super-fr/defaults/workflows/fr-goal.yaml:88,107,120,141,243,256; packages/fr/src/fr/record/apply.py:257-269
scope: unsure whether a direct `fr journal add --scope spec` is accepted mid-run; tagged in so the orchestrator decides visibly
R1's audit happens in implementation. Every step after spec-review emits `journal:plan` at most, and a record's journal scope follows its step's `emits:`. So the 37 spec-scope discoveries that coverage-report and R2 require cannot be written through the implement-phase records. The spec should say how they are written and when: for example, a `fr journal add --scope spec` per page outside a step record if fr accepts it, or the audit run where `journal:spec` is emitted. Otherwise the decision cannot be honoured as written.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-20T21:53:49+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · The upgrade effect on existing quiet and stealth repos is not stated

check: consistency
target: spec
evidence: R5, R8 (every mode, the whole page, exit 1); Design shape `.changes/… # minor`; AGENTS.md "Major = breaking CLI/plan-schema changes"
scope: unsure whether minor is wrong; the operator chose the shipped check (guard-activation), but its effect on consumers is unstated
Once a quiet or stealth repo with `.fr/docs.yaml` upgrades, every PR's `docs-check` and every `deliver` fails on any existing page with an unqualified repo-layout path. This happens even when the PR touches no page. Say so in R13's guide text and in the change summary, which should name the new failing finding. Settle whether minor is the right bump for a new failure in a CI gate.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-20T21:53:49+00:00 state=open review_scope=out -->
### s14 · finding [open] (reviewer: out of scope) · The repo notes still say epics are `repo`-only and live at docs/fr/epics/<slug>.md

check: codebase
target: spec
evidence: AGENTS.md:49-60; packages/fr/src/fr/commands/epic_cmd.py:6-9; docs/epics.md:264-272
scope: an existing placement error in a file that is not a published page; R1 audits the 37 pages only
AGENTS.md says "every verb refuses outside the `repo` placement first (R1)". epic_cmd and docs/epics.md say every epic lives in the shared epic root on the placement branch under quiet and stealth. R13 already edits the repo notes, so this could be fixed in passing. Otherwise it is a separate fix.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-20T21:53:49+00:00 -->
### spec-review · review · independent spec review: 14 findings

verified:
- fr-config/.fr/docs.yaml:1-6 and docs/{*,explainers/*,reference/*}.md — 13 + 16 + 8 = 37 pages
- docs/docs-currency.md:38-40 — "Make .fr/docs.yaml … `git add` both" comes before the placement text at :48-50
- docs/epics.md:32-33 — `docs/fr/epics/<slug>.md` and the archive move stated for every placement; quiet layout only at :264-272
- packages/fr/src/fr/epic/root.py:298 — `closed.yaml` in `epics/<slug>/`
- packages/fr/src/fr/docs/gate.py:29-41 — `evaluate`, the one evaluation
- packages/fr/src/fr/docs/check.py:17-23 — `Finding(kind, page, paths, message)`
- packages/fr/src/fr/docs/render.py:18-31 — `findings_text`
- packages/fr/src/fr/docs/load.py:28-52 — `load_config` resolves `config_space` and wraps SettingsError
- packages/fr/src/fr/config/space.py:224-234,461 — `ConfigSpace.placement`, `config_space`
- packages/fr/src/fr/commands/docs_cmd.py:37-63 — check modes (with a base, or structure only on the default branch), exit 1 on findings
- .github/workflows/ci.yml:537-559 — `docs-check` runs `fr docs check`
- packages/fr/src/fr/run/evidence/derived.py:91-133 — deliver's `docs_witness` calls `evaluate`
- packages/fr/src/fr/lenses/resolve.py:28-92 — shipped lookup, `load_config`, `apply_config` (replacement source)
- packages/fr/src/fr/lenses/model.py:105-122 — `LensConfig{disable, lenses, require}`
- packages/fr/src/fr/lenses/accumulate.py:8,169-175 — a rule-required lens that is not effective is a LensError (R12's merge-order claim)
- packages/fr/src/fr/config/migrate.py:337-340,375-388,476 — `SpaceWriter.propose`, `QuietWriter.propose`, `writer_for`
- packages/fr/src/fr/commands/repos_cmd.py:103-128 — `fr repos sync` proposes through `writer_for(root).propose`
- packages/fr/src/fr/commands/lenses_cmd.py — no `reset` verb today (spec adds it)
- plugins/super-fr/defaults/lenses/ — the four shipped lenses; no docs-accuracy yet
- fr-config/.fr/lenses.yaml:1-13 — the repo's own `docs-accuracy` lens and its `require` rule
- tests/unit/test_tripwire_shipped_defaults.py:345-366 — pins four lenses and the closing sentence
- scripts/sync-defaults-data.py, scripts/sync-readme.py, scripts/build-site.py:12,135 (`docs/x.md` -> `guides/x.html`) exist
- tests/integration/test_scenarios.py, tests/scenarios/_docs_fixture.sh exist
- .claude/rules/explainers-currency.md, plugins/super-fr/rules/docs-currency.md, docs/review-lenses.md exist
- packages/fr/src/fr/commands/settings_cmd.py:573 — `fr settings paths`
- packages/fr/src/fr/gates.py:27 — `developer` is a gate; verifications/candidate.yaml exists
- fr features/2026-12/docs-placement-accuracy/acceptance.yaml — three rows covering R1-R14
- decisions lens-home, guard-activation, verification-choice, coverage-report honoured by R10-R12, R5/R7/R8, Verification, R2; child-models is process only

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-20T21:53:49+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · fr lenses reset proposes a configuration-branch PR whose early merge breaks released fr's lens review; check what it writes and against which base

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The change fragment's path is the repo-placement path; in this quiet repo it belongs on fr

Design shape now records the fragment with `fr change add --bump minor` (fr: features/2026-12/docs-placement-accuracy/change.yaml); the .changes/ line is gone.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R3 misstates the `fr settings init` default it tells the pages to state "as the code has them"

New R3a states the defaults as settings_cmd.init has them: quiet only on a fresh origin, repo without an origin, --repo/--quiet/--stealth, fr placement move --to quiet for an existing fr repo.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A whole list or table is one block, so one qualifier anywhere in it exempts every other item

R5 now takes qualification per unit (paragraph, list item, table row, block quote) plus the introducing paragraph and the heading chain; R6 stays at list/paragraph/fence level; R9 adds the qualified-sibling case.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Nothing in the spec lets false placement claims in generated text be fixed at their source

R3 now says a claim in a generated section is fixed in its help string or skill description and regenerated with sync-readme.py (help text only); the help-string sources are in the Design shape.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The Design's path match does not implement R5's "exists only under repo" and has no left boundary

R5 now gives one grammar (left boundary, root followed by / or ending the path) and skips a root under which the product tracks files, so a repo's own docs/acceptance/ is not reported; R9 pins the boundaries and the tracked root.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: R5 and the Design define a fenced block's qualification differently; comment stripping is unspecified

R5 and the Design now agree: a fence is qualified by its introducing unit or a comment line (#, //, <!-- -->) inside it, never by other fence lines; R7 says front matter and comments outside fences become blank lines and line numbers stay the source's.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The second placement read in evaluate() escapes the error handling; each page is also read twice

Design: load_config hands back the placement it resolved inside its SettingsError wrap, Page keeps the text load_pages read, evaluate takes the placement; R8 makes an unreadable placement exit 2 or a deliver refusal; R9 tests it.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: `fr lenses reset` writes inside a group the migration trigger exempts because it "writes nothing"

R11 says lenses stays exempt from the migration trigger because reset writes configuration only; the Design updates the module docstring, group help and the trigger note, all in the shape.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: Under quiet, reset builds the new file from the worktree but proposes it against the fetched tip

R11 and the Design now fetch the configuration branch, build from the fetched tip via writer.tip(space.tree_path(...)), refuse when no configuration branch exists, keep key order, say comments are dropped, and write an empty mapping when nothing remains.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R12's "merge only after a release carries the lens" is an untracked after-merge step, and a row cites it

R12 now records the merge-after-release condition as an owed spec-journal entry filed at deliver; the row docs-accuracy-lens-shipped no longer cites R12.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: The Design shape omits most of the files R13 and the lens change touch, including tests that will break

The Design shape now lists the mirrors, the agents kind bump files, the generated README/cli.md sections, AGENTS.md, trigger.py, the Finding docstring and the three tests that pin four lenses.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The per-page spec-journal discoveries R2 needs have no step that can write them during the audit

R2 and the Design say each audit phase returns one disposition per page and the orchestrator records it with `fr journal add --scope spec --kind discovery`.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-20T21:53:49+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: The upgrade effect on existing quiet and stealth repos is not stated

R13 now says an existing quiet or stealth repo with unqualified repo-layout advice fails fr docs check on any PR after upgrading, that the guide and change summary say so, and that minor is the bump (new check and verb, no CLI or schema break).

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-20T21:53:49+00:00 state=open resolves=s14 out_of_scope=true -->
### s14-resolved · finding [out-of-scope] · resolves s14: The repo notes still say epics are `repo`-only and live at docs/fr/epics/<slug>.md

AGENTS.md's epic notes predate this change and are not a published page; R1 audits the 37 pages only and the operator asked for no unrelated fixes, so this run does not edit them.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-20T21:54:07+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  docs-accuracy-lens-shipped: developer
  docs-check-placement-advice: developer
  docs-placement-first-use-guidance: none
row_kinds:
  docs-accuracy-lens-shipped: candidate
  docs-check-placement-advice: candidate
  docs-placement-first-use-guidance: none
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-docs-placement-accuracy--placement-p2 created=2026-12-20T21:56:21+00:00 -->
### phase-split-2026-12-docs-placement-accuracy--placement-p2 · decision · ask: the shipped docs-accuracy lens and fr lenses reset (R10-R13) are their own reviewable ask

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-docs-placement-accuracy--placement-p3 created=2026-12-20T21:56:37+00:00 -->
### phase-split-2026-12-docs-placement-accuracy--placement-p3 · decision · ask: auditing and correcting the published pages (R1-R4, R3a, R14) is its own ask, starting with the 13 guides

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-docs-placement-accuracy--placement-p4 created=2026-12-20T21:56:54+00:00 -->
### phase-split-2026-12-docs-placement-accuracy--placement-p4 · decision · review-size: the 16 explainers (about 6,200 lines, 01-fr-goal.md alone 2,166) are too large to review with the guides

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-docs-placement-accuracy--placement-p5 created=2026-12-20T21:57:10+00:00 -->
### phase-split-2026-12-docs-placement-accuracy--placement-p5 · decision · review-size: the 8 reference pages plus the help-string sources of the generated CLI tree are a separate review

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-docs-placement-accuracy--placement-p3-1 created=2026-12-20T21:58:28+00:00 -->
### phase-split-2026-12-docs-placement-accuracy--placement-p3-1 · decision · review-size: the 37-page audit (R1-R4, R3a, R14) is split by section; the 13 guides (about 3,900 lines) are one reviewable diff

<!-- fr:journal kind=discovery scope=spec id=page-cloud-setup created=2026-12-20T23:32:46+00:00 -->
### page-cloud-setup · discovery · docs/cloud-setup.md: corrected

Phase 3 audit.

Findings:
- 30: tells the reader to set merge_method in `.fr/triage.yaml` without saying the file is on fr-config under quiet (config/migrate.py:51-58 QUIET_FILES; triage/collect.py:1292 reads it at forge_ref)

Changed: The merge-method row says .fr/triage.yaml is in the configuration space, on fr-config under quiet.

<!-- fr:journal kind=discovery scope=spec id=page-docs-currency created=2026-12-20T23:33:01+00:00 -->
### page-docs-currency · discovery · docs/docs-currency.md: true-as-written

Phase 3 audit.

Findings:
- none

Changed: Nothing. Re-read whole after phase 1's rewrite; the adoption steps, the config, CI fetch and build sections match docs/load.py:39-63 and scripts/build-site.py:1250-1290.

<!-- fr:journal kind=discovery scope=spec id=page-epics created=2026-12-20T23:33:16+00:00 -->
### page-epics · discovery · docs/epics.md: corrected

Phase 3 audit.

Findings:
- 32-33: gives docs/fr/epics/<slug>.md and the move to docs/fr/implemented/epics/ as the only truth (artifacts/clean_layout.py:127 epics/<slug>/{epic.md,journal.md,closed.yaml}; epic/root.py:1-20)
- 86: the journal is given only as docs/fr/journals/epics/<slug>.md (paths.py:102)
- 'resolves live first, then archived', 'every live and archived spec', 'delivered when ... archived', 'If a move ... fails' state the repo behaviour without saying so (epic/speclink.py:59-70)

Changed: 'The file' opens with quiet and stealth (epic root epics/<slug>/ holding epic.md, journal.md, closed.yaml; FR_EPICS_DIR), then repo with its archive move. The journal, reference, spec-link, readiness and close passages are qualified per placement.

<!-- fr:journal kind=discovery scope=spec id=page-exit-gates-release-walk created=2026-12-20T23:33:31+00:00 -->
### page-exit-gates-release-walk · discovery · docs/exit-gates-release-walk.md: no-placement-claims

Phase 3 audit.

Findings:
- none

Changed: Nothing.

<!-- fr:journal kind=discovery scope=spec id=page-fr-writer-trust created=2026-12-20T23:33:46+00:00 -->
### page-fr-writer-trust · discovery · docs/fr-writer-trust.md: true-as-written

Phase 3 audit.

Findings:
- none

Changed: Nothing. The quiet fr/fr-config claims, the atomic push and the 3 attempts match git_policy/push.py:392,533-660.

<!-- fr:journal kind=discovery scope=spec id=page-gate-backfill created=2026-12-20T23:34:02+00:00 -->
### page-gate-backfill · discovery · docs/gate-backfill.md: corrected

Phase 3 audit.

Findings:
- 18-19: 'artifacts on the fr branch (the quiet or stealth placement)'; stealth uses the tracking repo (epic/root.py:73-80, gatebackfill/features.py:27)
- 105: the repo-file commands are said to be 'for your own chore PR'; under quiet and stealth they write on the placement branch (placement/ledger.py:1-12)
- 258-259: docs/acceptance/ and docs/fr/ clean, 'evidence comes from the working tree'; this holds for repo only (gatebackfill/close.py:36,198-216)
- 279: .fr/profiles.yaml not located (config/migrate.py:112,840-850)
- 294: 'reads .fr/settings.yaml on its default branch'; it reads fr-config when that branch holds a quiet switch (settings/remote.py:75-85, config/space.py:519)

Changed: Each claim is qualified per placement, and the settings read is corrected to fr-config.

<!-- fr:journal kind=discovery scope=spec id=page-herdr-control-sessions created=2026-12-20T23:34:18+00:00 -->
### page-herdr-control-sessions · discovery · docs/herdr-control-sessions.md: corrected

Phase 3 audit.

Findings:
- 42: set the runner in the repo's .fr/triage.yaml, without its configuration space (config/migrate.py:54)

Changed: That sentence says the file is on fr-config under quiet and is changed by a pull request into that branch.

<!-- fr:journal kind=discovery scope=spec id=page-merge-protection created=2026-12-20T23:34:33+00:00 -->
### page-merge-protection · discovery · docs/merge-protection.md: corrected

Phase 3 audit.

Findings:
- 'What the wave driver does with it' does not say the driver refuses a repo under the repo placement (triage/placement_gate.py:1-33 SERVED={quiet,stealth})
- 327/367/498: .fr/triage.yaml not located
- CI on demand: 'most pushes only record fr's progress', and the reused lane's 'full tree includes the records'; both hold only under repo

Changed: Adds the quiet/stealth-only rule and names .fr/triage.yaml on fr-config; the CI-progress and merge-tree sentences are qualified to repo.

<!-- fr:journal kind=discovery scope=spec id=page-omp created=2026-12-20T23:34:49+00:00 -->
### page-omp · discovery · docs/omp.md: no-placement-claims

Phase 3 audit.

Findings:
- none

Changed: Nothing.

<!-- fr:journal kind=discovery scope=spec id=page-ops created=2026-12-20T23:35:05+00:00 -->
### page-ops · discovery · docs/ops.md: corrected

Phase 3 audit.

Findings:
- 40: '# docs/fr/plans/<plan>/ops.yaml' unqualified (layout FR_PLANS_DIR)
- 158: fr ops trust --plan docs/fr/plans/<plan> unqualified
- 'Run it from a checkout that holds the run's cursor ... base clone' holds only under repo
- The stage table (stages 3 and 8: rebase, archive, housekeeping PR), the instance walkers, 'What the stage trusts' and 'When the default branch moved' state repo behaviour that contradicts the page's own 'Under quiet and stealth' section (ops/placement_writes.py; closeout)
- 535: docs/fr/implemented/journals/ is checked in the PR diff under every placement (ops/gate.py:69,1351)
- Stage 1: .fr/profiles.yaml lives on fr-config under quiet (ops/gate.py:66,1358)
- Ops-gap fix: 'fix on the PR branch' is wrong under quiet, where the fix goes on the artifact branch and the next run pins its new tip (ops/gate.py:1316-1324)

Changed: Fence comments give the plan folder per placement ($FR_PLANS_DIR), and a lead-in to the stage table says it describes repo. The walker, trust and default-branch sections and the gap fix are qualified per placement; .fr/profiles.yaml and .fr/triage.yaml are located on fr-config.

<!-- fr:journal kind=discovery scope=spec id=page-review-lenses created=2026-12-20T23:35:21+00:00 -->
### page-review-lenses · discovery · docs/review-lenses.md: corrected

Phase 3 audit.

Findings:
- Path rules as the union of the target's and the branch's, the default branch's lens texts, and the PR note on a changed .fr/lenses.yaml all hold only under repo. Under quiet and stealth both sides are fr-config's tip (lenses/rules.py:123-136), which contradicts the page's own .fr/lenses.yaml section.

Changed: Those three passages are qualified to repo, with the quiet/stealth rule added.

<!-- fr:journal kind=discovery scope=spec id=page-tester-gate created=2026-12-20T23:35:36+00:00 -->
### page-tester-gate · discovery · docs/tester-gate.md: corrected

Phase 3 audit.

Findings:
- tldr and stage 7: 'archives the run' / 'opens the housekeeping PR' hold only under repo; quiet and stealth close out (the page's own quiet section)
- 156: '# docs/fr/plans/<slug>/probes.yaml' unqualified
- 242: .fr/settings.yaml not located
- Example step 4 and 'Where do the records go?' ('evidence branch, never on the default branch'; last walker archives) contradict the quiet section

Changed: The tldr, the stage 7 row, the git.push/pr ask text, the example and the records section are qualified. probes.yaml is located via $FR_PLANS_DIR, and settings.yaml in the configuration space.

<!-- fr:journal kind=discovery scope=spec id=page-verification-strategies created=2026-12-20T23:35:51+00:00 -->
### page-verification-strategies · discovery · docs/verification-strategies.md: corrected

Phase 3 audit.

Findings:
- 80/89/143: .fr/triage.yaml, .fr/settings.yaml and the example .fr/verifications/staging.yaml not located (the page says elsewhere that strategies live in the configuration space)

Changed: Each mention names the configuration space, fr-config under quiet.

<!-- fr:journal kind=discovery scope=spec id=page-gate-backfill-2 created=2026-12-20T23:59:15+00:00 -->
### page-gate-backfill-2 · discovery · docs/gate-backfill.md: corrected (after the phase-3 review)

Also (review p3-r1, ec5a927123): under quiet and stealth, closeout outcome and set-status record in after-merge/ and push at once, a merged plan's --tick is refused, a merged feature's plan: key is discharged through its owed journal entry, and <plan-dir> means another feature's workspace. This supersedes the disposition page-gate-backfill.

<!-- fr:journal kind=discovery scope=spec id=page-review-lenses-2 created=2026-12-20T23:59:30+00:00 -->
### page-review-lenses-2 · discovery · docs/review-lenses.md: corrected (after the phase-3 review)

Also (p3-r2): the non-default merge target changes only the merge-base under quiet and stealth. This supersedes the disposition page-review-lenses.

<!-- fr:journal kind=discovery scope=spec id=page-ops-2 created=2026-12-20T23:59:45+00:00 -->
### page-ops-2 · discovery · docs/ops.md: corrected (after the phase-3 review)

Also (p3-r3, p3-r4): the git.pr ask paragraph, op-closure and outcome bullets qualified (artifact branch after the artifact pin under quiet and stealth). This supersedes the disposition page-ops.

<!-- fr:journal kind=discovery scope=spec id=page-tester-gate-2 created=2026-12-21T00:00:01+00:00 -->
### page-tester-gate-2 · discovery · docs/tester-gate.md: corrected (after the phase-3 review)

Also (p3-r5): the exit table has its own section with both placements' exit-1 causes. This supersedes the disposition page-tester-gate.

<!-- fr:journal kind=discovery scope=spec id=page-merge-protection-2 created=2026-12-21T00:00:17+00:00 -->
### page-merge-protection-2 · discovery · docs/merge-protection.md: corrected (after the phase-3 review)

Also (p3-r6): issue intake locates .fr/triage.yaml on fr-config under quiet; the earlier disposition overstated line 498 as fixed. This supersedes the disposition page-merge-protection.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-01-fr-goal created=2026-12-21T00:22:19+00:00 -->
### page-explainers-01-fr-goal · discovery · docs/explainers/01-fr-goal.md: corrected

Phase 4 audit.

Findings:
- tldr and line 76: the run record was said to be on the feature branch and in the PR; under quiet it is on fr (fr settings paths: FR_RUNS_DIR)
- 282-288: the .fr/ space was described as 'usually the repository itself', repo first (config/space.py:59)
- 318, 346, 557: run, records and usage paths named only for repo (artifacts/clean_layout.py:103-110)
- 403-407: the record was said to reach the PR and the archive; under quiet nothing moves
- 699-713: the record was said to be written inside the workspace
- 793: the spec file name was given only as -design.md; under quiet it is spec.md (clean_layout.py:91)
- 900-905 and 2141: the manual-phase note and the spec-and-plan PR were described only for repo
- 1013 and 1179: .fr/lenses.yaml and .fr/candidate-install were not located (config/space.py:68)
- 1033 and 1494: shape and pr-body file names given only for repo (artifacts/layout.py:326-327)
- 1103: 'the PR shows the sequence of steps' is true only under repo
- 1341 and 1358-1407: ops stage 8 and the close-out brief described only the repo housekeeping flow (run/closeout.py:397-412)
- 1443-1462: inputs table rows gave repo paths, and repo settings came first
- 1465-1478: 'one committed file read from the default branch' is the repo case; quiet reads fr-config
- 1519-1540: the housekeeping PR in the ask paragraph exists only under repo
- 1558-1567: R3a gaps: no 'no fr/fr-config branch' condition, --quiet and per-run stealth not stated (settings/initialize.py:116-121, commands/settings_cmd.py:158-164)
- 1633-1641: the page said fr ops gate and fr debt archive-pr refuse under quiet; ops gate works and archive-pr skips with exit 0 (commands/debt_cmd.py:532-539, isolation/rename.py:131-138)
- 2146: 'the same record is in the pull request' is true only under repo

Changed: Each statement above now names its placement, quiet first, and states the R3a defaults. I added a paragraph describing the quiet close-out brief and replaced the inputs-table rows and the settings intro. Reviewed stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-acceptance created=2026-12-21T00:22:33+00:00 -->
### page-explainers-fr-acceptance · discovery · docs/explainers/fr-acceptance.md: corrected

Phase 4 audit.

Findings:
- 32, 36: fragment path and old matrix.yaml given only for repo
- 222: init said it scaffolds the fragments dir, CI and rule; under quiet it scaffolds nothing (commands/acceptance_cmd.py:1279-1311)
- 296: report path given only for repo; under quiet it is written below the fr worktree (acceptance_cmd.py:275-280)
- 305 and the pin sections: scaffolded-CI publishing and pins apply only under repo
- 338: the weekly archive PR is repo-only (debt_cmd.py:532)
- 388: .fr/settings.yaml was not located

Changed: Quiet-first paths; init, report, CI and pin sections qualified as repo; configuration space named. Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-audit created=2026-12-21T00:22:48+00:00 -->
### page-explainers-fr-audit · discovery · docs/explainers/fr-audit.md: corrected

Phase 4 audit.

Findings:
- 88, 94: backfill was said to cover 'archived runs'; under quiet it covers merged features' runs and writes to after-merge/ (usage/backfill.py:89-99)

Changed: Table cell and paragraph now name both placements. Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-brainstorming-and-plan created=2026-12-21T00:23:02+00:00 -->
### page-explainers-fr-brainstorming-and-plan · discovery · docs/explainers/fr-brainstorming-and-plan.md: corrected

Phase 4 audit.

Findings:
- 56: spec given as <date>-…-design.md in the specs dir only
- 86, 98-100: plan create, self-review and pickup examples used docs/fr/plans paths, with quiet as an afterthought (plan_ops.py:293-296, clean_layout.py:956-978)

Changed: The worked example now leads with quiet ($FR_SPEC_FILE, --slug webhook-rate-limit, $FR_PLANS_DIR/…), followed by the repo fence. Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-debugging created=2026-12-21T00:23:17+00:00 -->
### page-explainers-fr-debugging · discovery · docs/explainers/fr-debugging.md: corrected

Phase 4 audit.

Findings:
- 47: 'the fix's pull request carries a cursor' is true only under repo
- 116-126: the housekeeping PR in the ask paragraph is repo-only
- 134: debug journal path given only for repo (FR_DEBUG_JOURNALS_DIR)
- 160: .fr/docs.yaml not located
- 182-185: unpushed journal commits were said to leave the PR without its review record; under quiet they are on fr and pushed by fr push
- 219: the journals/debug note is repo-only

Changed: Each qualified, quiet first. Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-devops-gate created=2026-12-21T00:23:32+00:00 -->
### page-explainers-fr-devops-gate · discovery · docs/explainers/fr-devops-gate.md: corrected

Phase 4 audit.

Findings:
- 84-92: the stage table (rebase, archive, housekeeping PR) is repo-only and contradicted the page's quiet section
- 87-95: 'evidence only to the ops branch'; .fr/triage.yaml location given with repo first; under repo no driver serves the queue (triage/placement_gate.py)
- 96-101: the ask paragraph's housekeeping PR is repo-only
- 103-139: the default-branch-moved section is repo-only
- 258-262, 279-284: archive-held lines and 'tick on the ops branch' are repo-only
- 341 vs 353: inside the quiet section, 'the ops branch is never pushed' contradicted stage 8's code PR push (ops/product_pr.py)
- 382: 'archived journals' is repo-only (ops/gate.py:1351)

Changed: Added a repo lead-in before the table and the default-branch section, and qualified the remaining statements. "Until stage 8 the ops branch is never pushed". Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-dispatch created=2026-12-21T00:23:47+00:00 -->
### page-explainers-fr-dispatch · discovery · docs/explainers/fr-dispatch.md: corrected

Phase 4 audit.

Findings:
- 46-47: the first worked example used docs/fr/plans before the quiet section (commands/common.py:71-91 resolves ids under quiet)
- 49, 248: the archive hint is repo-only
- 66-72: the staged tracking_issue writeback and its commit and push are repo-only
- 181: .fr/settings.yaml not located
- 304: 'needs the plan and spec merged first' is the repo case

Changed: Quiet fence by plan id, then the repo fence; the other statements qualified. Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-exit-gates created=2026-12-21T00:24:02+00:00 -->
### page-explainers-fr-exit-gates · discovery · docs/explainers/fr-exit-gates.md: corrected

Phase 4 audit.

Findings:
- stale: covered guides gate-backfill.md and verification-strategies.md changed in phase 3
- 84: .fr/triage.yaml remap not located
- 126: 'passing needs no commit' is false under quiet, where fr gate pass appends to after-merge/gate-passes.yaml and pushes it (commands/gate_cmd.py:724-765)
- 130-140: 'walked on the default branch', and the driver's placement not stated (triage/placement_gate.py)

Changed: Each qualified; the stamp records the stale guides as placement-only changes.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-init created=2026-12-21T00:24:16+00:00 -->
### page-explainers-fr-init · discovery · docs/explainers/fr-init.md: corrected

Phase 4 audit.

Findings:
- 33-41: R3a defaults incomplete: the fresh-origin conditions, --quiet, --stealth and per-run stealth were missing (settings/initialize.py:90-216)
- 60-70: the worked example said scaffold commits both and adds to .fr/profiles.yaml; under quiet it commits nothing, refuses once fr-config holds the file, and otherwise writes .devcontainer/fr-profiles.yaml, which fr ignores (isolation/scaffold.py:721-782, config/space.py:617-634)
- 113-117: the hand-back led with repo
- tldr 'commits'; profiles.yaml location unstated

Changed: The placement section is now an R3a list. The worked example and the hand-back lead with quiet. Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-isolation created=2026-12-21T00:24:31+00:00 -->
### page-explainers-fr-isolation · discovery · docs/explainers/fr-isolation.md: corrected

Phase 4 audit.

Findings:
- 175-178: the hook was said to read the switch on origin/fr; it reads origin/fr-config:.fr/settings.yaml, and the old copy only before 9.2 (hooks/lib/fr-isolation-decision.sh:430-431, 491-526)
- 184: fr settings paths is asked when either ref may exist
- 270-278: the configuration table led with repo; R3a defaults incomplete
- 361-366: 'scaffolding commits the profile' is repo-only
- 405: a forced down preserving records under docs/fr/ is repo-only (isolation/preserve.py:73-75)

Changed: Each corrected and qualified; the table reordered quiet first. Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-progress created=2026-12-21T00:24:45+00:00 -->
### page-explainers-fr-progress · discovery · docs/explainers/fr-progress.md: corrected

Phase 4 audit.

Findings:
- 37-46: 'merged only when every agentic phase is on the default branch' is the repo rule; under quiet a plan merges with its feature's branch (closeout.py:249-256)
- 57: fr status example given only with a docs/fr/plans path
- 92: hand-edit heading and text named only docs/fr/
- 113-140: the archive section treated repo as 'the default placement'; git mv and staging are repo-only

Changed: Quiet first in each, plus fr closeout feature; heading renamed (no inbound anchors). Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-show-me created=2026-12-21T00:25:00+00:00 -->
### page-explainers-fr-show-me · discovery · docs/explainers/fr-show-me.md: corrected

Phase 4 audit.

Findings:
- 69: shape file name led with repo
- 80-81: 'fr archive moves the shape file' is repo-only

Changed: Quiet first; under quiet nothing moves. Stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-triage created=2026-12-21T00:25:15+00:00 -->
### page-explainers-fr-triage · discovery · docs/explainers/fr-triage.md: corrected

Phase 4 audit.

Findings:
- 244: triage.state_repo in .fr/settings.yaml not located
- 352: queue: in .fr/triage.yaml not located
- 401: lane_owners in .fr/triage.yaml not located

Changed: Configuration space named at each place that sends the reader to set a key.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-fr-wave-driver created=2026-12-21T00:25:30+00:00 -->
### page-explainers-fr-wave-driver · discovery · docs/explainers/fr-wave-driver.md: corrected

Phase 4 audit.

Findings:
- stale: covered docs/cloud-setup.md changed in phase 3
- 38: 'You archive each finished run' (the driver serves quiet and stealth only; triage/placement_gate.py)
- .fr/triage.yaml and .fr/settings.yaml mentions not located
- 448-453: close-out waits for the wave; contradicts §3 (triage/batch_closeout.py:59-70)
- 455-461: a migration 'before it archives'; fr.closeout runs none
- 463-469: a close-out session reopened over a late PR; no revive code remains
- 486: 'the wave's close-out leaves it out'
- figure wave-of-batches*.svg: 'post_merge, archive'

Changed: One configuration-space paragraph near the top. The three collected-close-out statements removed; post_merge restart sentences kept. Tidies wording and SVG figure text fixed. Queue-entry wording left to

<!-- fr:journal kind=discovery scope=spec id=page-explainers-index created=2026-12-21T00:25:44+00:00 -->
### page-explainers-index · discovery · docs/explainers/index.md: corrected

Phase 4 audit.

Findings:
- terminal lines, flow and guarantees: no placement claims
- figure wave-of-batches (scripts/site/figures/wave-of-batches.svg:48, .narrow.svg:28): 'archive' as the driver's close-out

Changed: Figure source corrected (shared with fr-wave-driver); index.md text unchanged except its stamp.

<!-- fr:journal kind=discovery scope=spec id=page-explainers-why-fr created=2026-12-21T00:25:59+00:00 -->
### page-explainers-why-fr · discovery · docs/explainers/why-fr.md: corrected

Phase 4 audit.

Findings:
- 62-63, 151: 'spec and plan stored in the repo' left their placement unstated (on fr under quiet)
- 84-85: a front-loaded manual phase pausing after a spec-and-plan PR is repo-only

Changed: Each qualified. Stamp updated.

<!-- fr:journal kind=decision scope=spec id=r3a-stealth-correction created=2026-12-21T00:43:14+00:00 -->
### r3a-stealth-correction · decision · R3a corrected after review p4-r1: --stealth writes a stealth target's settings; stealth itself is chosen per run

Phase-4 review p4-r1 found that R3a listed --stealth beside --repo and --quiet as a way to choose the placement. settings_cmd.py:120-124,357-417 shows that --stealth only writes a stealth target's settings on the tracking repo's <branch>-config, and settings/load.py:290-297 refuses stealth as a repo setting. R3a now reads: '--repo and --quiet choose explicitly; --stealth <repo>@<branch> writes a stealth target's settings on the tracking repo's <branch>-config; ...; stealth itself is always chosen per run, never by repo settings.' The corrected spec.md lands on fr through the operator's placement-lock-protected checkpoint (spec.md blob a1127f0a39), not a hand commit. The docs are verified against the corrected R3a.

<!-- fr:journal kind=discovery scope=spec id=page-reference-acceptance-matrix created=2026-12-21T01:00:23+00:00 -->
### page-reference-acceptance-matrix · discovery · docs/reference/acceptance-matrix.md: corrected

Phase 5 audit.

Findings:
- :22 fragment given only as docs/acceptance/features/<slug>.yaml, and legacy.yaml unplaced; under quiet/stealth it is the feature's acceptance.yaml and repo/legacy-acceptance.yaml (clean_layout.py:133-134,337-347)
- :26 fold 'in the order the default branch's history added them' is repo-only; quiet/stealth fold in merge order
- :62 'after a feature merges its files are frozen / after-merge/acceptance.yaml' is the quiet/stealth layout, but the paragraph named no placement
- :104-110 slug is the spec file name and only `fr archive` moves it, both repo-only; under quiet the slug is the feature id, <feature id>--<plan> for a plan
- :123 docs/acceptance/matrix.yaml migration, plus the -design.yaml paragraphs, are repo-layout product files
- :148 artifacts.acceptance in .fr/settings.yaml did not say it is in the configuration space (fr-config under quiet)
- Commands fence: init scaffolds docs/acceptance/features/ and the workflow; under quiet/stealth `_init_quiet` scaffolds nothing (acceptance_cmd.py:1279-1313). report said 'git-ignored'; under quiet it lands in the fr worktree (acceptance_cmd.py:279-284)
- Reports/per-PR gate/Pins sections said the CI is scaffolded with no placement; only under repo, and --refresh-ci is refused under quiet/stealth
- Debt-job credentials: archive-pr's push is repo-only; under quiet/stealth it prints skipped: (debt_cmd.py:530-540)

Changed: Opening of 'Where the rows live' puts quiet/stealth first, then repo, and covers legacy rows and fold order. The after-merge paragraph and the logical slugs say which placement they mean. The settings key names its configuration space and moved above a new '### Older layouts (the `repo` placement)' heading that holds the matrix.yaml and -design migrations. The init/report fence comments, reports, gate, pins and debt-token paragraphs are qualified. Reviewed stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-reference-cli created=2026-12-21T01:00:38+00:00 -->
### page-reference-cli · discovery · docs/reference/cli.md: corrected

Phase 5 audit.

Findings:
- ':40 `fr archive` row: move plans and specs under implemented/; under quiet/stealth nothing moves, and only --branch runs (archive_cmd.py:1364-1371)'
- generated `fr archive`: same claim, from the cli.py:144 help string
- generated `fr acceptance init`: 'Scaffold matrix + CI workflow...'; nothing is scaffolded under quiet/stealth (acceptance_cmd.py:1279-1313)
- generated `fr init scaffold`: 'Write and commit ... (.fr/profiles.yaml)'; under quiet nothing is committed (scaffold.py:721-737) and the entry goes to .devcontainer/fr-profiles.yaml until fr-config holds .fr/profiles.yaml, then it refuses (scaffold.py:759-782); refused under stealth. <profile> also rendered as a raw HTML tag
- generated `fr init agents`: 'and commit them'; nothing is committed under quiet (scaffold.py:740-746); refused under stealth
- generated `fr journal add`: docs/fr/journals/<slug>.md; under quiet/stealth a journal is a file in the feature's or epic's directory (clean_layout.py:100-114)
- generated `fr run cost`: docs/fr/usage/<run>.yaml then implemented/usage/; under quiet/stealth it reads after-merge/usage then the run's own usage.yaml (usage/file.py:216-226)
- generated `fr usage backfill`: implemented/usage/<run>.yaml; under quiet/stealth it writes after-merge/usage/<run>.yaml (usage/backfill.py:89-115)
- generated `fr debt archive-pr`: opens the archive PR; under quiet/stealth it skips (debt_cmd.py:530-540)
- `fr settings init --stealth` option help (Main's item): said it writes 'on the stealth tracking branch <repo>@<branch>'; init_stealth writes <target-dir>/.fr/settings.yaml on the tracking repo's <branch>-config (settings_cmd.py:357-417, config/space.py:426-454), and stealth is chosen per run
- `fr status` (p4 discovery): its repo-only docstring is overridden by the cli.py:141 help=, so it reaches neither --help nor the tree; no change

Changed: Help text only, in cli.py and the acceptance, init (scaffold, agents), journal, run, usage, debt and settings command modules, then regenerated with scripts/sync-readme.py (README's `fr archive` cell too; --check is in sync). The `fr archive` table row now puts repo first and then quiet/stealth --branch. Reviewed stamp updated. No test asserted the old texts.

<!-- fr:journal kind=discovery scope=spec id=page-reference-components created=2026-12-21T01:00:52+00:00 -->
### page-reference-components · discovery · docs/reference/components.md: corrected

Phase 5 audit.

Findings:
- .fr/profiles.yaml was named twice without its configuration space (fr-config under quiet; config/space.py:557-614)
- '`fr init scaffold --ci ... --tracking ...` writes them' is true only under repo; under quiet it writes .devcontainer/fr-profiles.yaml, which fr ignores while fr-config exists, and it refuses under stealth (scaffold.py:759-782)

Changed: The forge requirement and the Services paragraph name the configuration space with quiet first (a PR to fr-config, link to fr-init), and keep scaffold for repo. Reviewed stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-reference-dispatch-lifecycle created=2026-12-21T01:01:06+00:00 -->
### page-reference-dispatch-lifecycle · discovery · docs/reference/dispatch-lifecycle.md: corrected

Phase 5 audit.

Findings:
- 'forge settings (.fr/settings.yaml on its default branch)': under quiet they are read at fr-config (settings/remote.py remote_settings_text, config.space.forge_ref)
- .fr/plan-config.yaml was not placed in its configuration space (validate-plans.sh:66-83 reads FR_PLAN_CONFIG_FILE)
- the repos sync --yes fence comment 'write plan-config.yaml in place' is repo-only; quiet/stealth open a PR

Changed: The settings paragraph names fr-config under quiet and the default branch under repo. plan-config names its space and FR_PLAN_CONFIG_FILE. The fence comment covers both placements. Reviewed stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-reference-hermes created=2026-12-21T01:01:21+00:00 -->
### page-reference-hermes · discovery · docs/reference/hermes.md: true-as-written

Phase 5 audit.

Findings:
- none

Changed: nothing: its only path claims (~/.hermes, .fr/isolation-allow in the working tree, the VERSION file) hold under every placement

<!-- fr:journal kind=discovery scope=spec id=page-reference-install created=2026-12-21T01:01:35+00:00 -->
### page-reference-install · discovery · docs/reference/install.md: no-placement-claims

Phase 5 audit.

Findings:
- none

Changed: nothing

<!-- fr:journal kind=discovery scope=spec id=page-reference-plan-model created=2026-12-21T01:01:49+00:00 -->
### page-reference-plan-model · discovery · docs/reference/plan-model.md: corrected

Phase 5 audit.

Findings:
- :18 'lives ... under docs/fr/plans/, so it is reviewed, branched and merged like code' is repo-only; under quiet it is on the fr branch in the feature's directory, under stealth on the tracking branch
- :23 folder fence `docs/fr/plans/<slug>/` with dated slugs; under quiet/stealth it is plans/<name>/ in the feature dir, id <feature id>--<plan>, and it holds journal.md
- tldr 'stored in the repo it changes' is false under stealth
- `create` paragraph named quiet only; stealth commits in the tracking clone (records_commit.py StealthPushError path)

Changed: Opening and tldr lead with placement (quiet, stealth, FR_PLANS_DIR, then repo). The folder section has a placement-first lead-in and a generic <plan folder>/ tree. The create paragraph adds stealth. Reviewed stamp updated.

<!-- fr:journal kind=discovery scope=spec id=page-reference-workflow-shapes created=2026-12-21T01:02:04+00:00 -->
### page-reference-workflow-shapes · discovery · docs/reference/workflow-shapes.md: corrected

Phase 5 audit.

Findings:
- :168 docs/superpowers/workflows/ override is the old repo layout in the product checkout
- cursor paragraph led with the repo path docs/fr/runs/<run-id>.yaml; under quiet/stealth it is runs/<run>/run.yaml below the feature dir (clean_layout.py:102-110)
- 'copy the shipped file to .fr/workflows/' did not say it is a configuration-branch PR under quiet/stealth
- workflows.disabled in .fr/settings.yaml did not name the configuration space

Changed: The cursor path now puts quiet/stealth first (FR_RUNS_DIR), then repo. The override copy says PR versus checkout. The old override is qualified as the repo layout. The disabled key names fr-config. Kept the meaning of the #2141/#2144 text. Reviewed stamp updated.

<!-- fr:journal kind=owed scope=spec id=fr-config-lens-reset-after-release created=2026-12-21T01:35:48+00:00 -->
### fr-config-lens-reset-after-release · owed · Merge the fr-config pull request that drops this repo's docs-accuracy lens only after a released fr ships the lens

owed_key: row:docs-accuracy-lens-shipped

fr lenses reset docs-accuracy --yes proposed .fr/lenses.yaml on fr-config without this repo's own docs-accuracy definition. The proposal branch is fr-config-proposal/lenses-bfe99961a2, and the configuration app opens its pull request. fr-config's path rule still requires docs-accuracy. Once the definition is gone, any fr release that does not ship the lens (every release before this change) refuses the lens review of a docs change (fr.lenses.accumulate). So the operator merges that pull request only after a release that includes this change is installed wherever lens reviews run. Discharge: resolve this entry fixed once the pull request is merged after such a release.

<!-- fr:journal kind=finding scope=spec id=fr-config-lens-reset-after-release-resolved created=2026-12-21T01:38:18+00:00 state=open resolves=fr-config-lens-reset-after-release filed_as=derio-net/super-fr#2153 -->
### fr-config-lens-reset-after-release-resolved · finding [filed → derio-net/super-fr#2153] · resolves fr-config-lens-reset-after-release: Merge the fr-config pull request that drops this repo's docs-accuracy lens only after a released fr ships the lens

Filed at deliver as derio-net/super-fr#2153; still owed until discharged.

<!-- fr:journal kind=finding scope=spec id=s14-resolved-2 created=2026-12-21T01:38:18+00:00 state=open resolves=s14 tracked_by=https://github.com/derio-net/super-fr/issues/2152 -->
### s14-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2152] · resolves s14: The repo notes still say epics are `repo`-only and live at docs/fr/epics/<slug>.md

Filed at deliver as https://github.com/derio-net/super-fr/issues/2152.
