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
