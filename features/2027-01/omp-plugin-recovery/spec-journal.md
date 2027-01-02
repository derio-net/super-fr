<!-- fr:journal-schema=8 -->
# Journal: 2027-01-omp-plugin-recovery

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-02T09:33:10+00:00 input=true -->
### brief · discovery · Operator brief

hmm, isn't a check of all running sessions in a system during installation a bit too invasive? What does omp do when that happens? In claude code, a `/refresh-plugins` fixes it or a restart of the harness. We need a recovery path I think, that each session can do itself. What are our options here? Start a new omp/Opus 5.6 session to brainstorm it please

Context: super-fr upgraded 11.21.1 to 11.22.0 via bootstrap while wave workers were running. omp removed the old versioned marketplace plugin directory. One existing session's task tool said Unknown agent "fr-spec-reviewer" after fr had issued a spec-review ticket but before any dispatch. Restoring the original pinned plugin files from the exact old release worked; same ticket, same reviewer. This was an emergency workaround, not a desired requirement. The operator challenges my earlier suggestion of scanning sessions to retain versions. Start with omp://marketplace.md on /reload keep vs /reload and restart, task-agent discovery, extension/hook behavior and cache. Check which apply after an EXTERNAL upgrade vs TUI change, what an agent can initiate itself vs an operator, how to preserve worktree, held tickets, answers, and avoid duplicate dispatch or mixing incompatible guards/agents. Separate supported facts from what needs a disposable test. Compare session-local detection + recovery, operator fallback, and whether anything belongs upstream vs in fr. Give the operator a concrete recommendation and discuss in your own tab before settling any decisions. No need to report back to the orchestrator unless blocked on launch.

<!-- fr:journal kind=decision scope=spec id=fixed-path-first created=2027-01-02T12:22:07+00:00 decided_by=operator -->
### fixed-path-first · decision · Give omp one fixed plugin path, if a disposable test passes

Asked: "Are you happy with C first on that condition?" (C: a fixed plugin path; condition: a throwaway-profile test shows a live session keeps finding its agents across an upgrade).
Operator: "yes, C first if the test passes."
The operator had challenged the first recommendation, which skipped C.

<!-- fr:journal kind=decision scope=spec id=old-guards-with-notice created=2027-01-02T12:22:07+00:00 decided_by=operator -->
### old-guards-with-notice · decision · A session keeps working with its loaded guards and shows a notice

Asked: may a session keep working with its old guards until someone reloads it?
Operator: "continue with the old guards, just show a notice".
Rejected: holding dispatches until a reload; a "reload required" release flag.

<!-- fr:journal kind=decision scope=spec id=scope-and-verification created=2027-01-02T12:22:07+00:00 decided_by=operator -->
### scope-and-verification · decision · Five-part scope without an automatic error hint, verified with candidate

Asked: "Are you happy with that scope, including dropping A, and with `candidate` as the check?"
Operator: "yes, happy with the scope, drop A, and candidate is fine".
Scope: fixed path; binding kept on reload; rules kept in memory; stale-guard notice; installer message for the one-time move. The omp fix is proposed upstream separately.

<!-- fr:journal kind=discovery scope=spec id=disposable-upgrade-test created=2027-01-02T12:22:07+00:00 -->
### disposable-upgrade-test · discovery · With version "current", a live omp session survives an external upgrade

omp 19.9.2, real CLI, a copy of this plugin, scripted model, throwaway HOME; the operator's omp plugin registry and cache listing were identical before and after.
Versioned: the dispatch after the upgrade failed preflight with Unknown agent "fr-spec-reviewer"; after reading skill://fr-goal it ran with the new agent file but without fr's rules.
Version "current": both dispatches after the upgrade ran with the new agent file and new rules.
Moving the source: adding over the old marketplace name is refused; remove, add, then upgrade leaves only the "current" directory.
Not tested: /reload and /reload keep, the binding across a reload, a dispatch during the directory swap.

<!-- fr:journal kind=finding scope=spec id=s1 created=2027-01-02T12:39:05+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R3's first recovery path brings back agents but not fr's rules

check: consistency
target: spec
evidence: spec "What omp does today" table, row 3 ("fr rules in the new subagent": versioned → missing); journal disposable-upgrade-test ("after reading skill://fr-goal it ran with the new agent file but without fr's rules"); spec R3; packages/fr-omp-extension/src/index.ts:55-58 (PLUGIN_ROOT comes from the module's own directory, which the move deletes)
scope: R3 is new in this change, and the recovery it prints leaves a session in a state the spec itself measured as broken
A session open during the one-time move runs the old extension from a deleted directory. If it recovers by reading `skill://fr-goal`, every subagent it dispatches afterwards runs without fr's rules. R6 cannot help, because that session is not running the new code. The spec should make `/reload keep` the recovery that restores rules and say so in the printed message and in docs/omp.md (R9). If it keeps the skill-read path, it should say the rules stay missing until a reload.

<!-- fr:journal kind=finding scope=spec id=s2 created=2027-01-02T12:39:05+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R7's notice is checked only when the status line refreshes, and that rarely happens mid-run

check: codebase
target: spec
evidence: spec "Notice (R7)" ("compares it with VERSION on disk each time it refreshes the status line"); packages/fr-omp-extension/src/index.ts:406-409 (refreshStatus), called only at :429 (session_start) and :463 (tool_result after a bind command)
scope: R7 is a requirement of this change, and the design as written does not deliver it for the sessions it is meant for
Today the status line refreshes at session start, when the release cannot be stale, and after an `fr isolation` bind command. A wave worker upgraded under it mid-run may never run another bind command, so it never shows the notice. The spec should name the events that run the comparison, for example before_agent_start, tool_result of any tool, or before_subagent_spawn. It should keep the check cheap, since it is one file read.

<!-- fr:journal kind=finding scope=spec id=s3 created=2027-01-02T12:39:05+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Reading the rules once at module load drops the retry and can cache "no rules" for the whole process

check: codebase
target: spec
evidence: spec "Rules (R6)"; packages/fr-harness-core/src/rules.ts:37-50 (a missing dir is `{rules: [], complete: true}`); packages/fr-omp-extension/src/index.ts:337 and :410-415 (an incomplete load is retried today); :75-76 and :317 (`rulesDir` test seam); :654 (`export default createExtension()`)
scope: R6's new caching changes existing retry behaviour and can undo R6's own guarantee
If the module loads while omp is swapping the directory, the read finds no `rules/`. That read counts as complete, so it is cached as empty until the next reload, which is the opposite of what R6 asks. The spec also drops today's retry of an incomplete load, and a truly module-level read cannot honour `options.rulesDir`. The spec should say:
- the read happens in `createExtension` (module load for the default export);
- an incomplete load is still retried;
- an empty or missing rules directory at that point is not cached.

<!-- fr:journal kind=finding scope=spec id=s4 created=2027-01-02T12:39:05+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R2 sets plugin.json's version to `current` without saying why, and does not place VERSION

check: consistency
target: spec
evidence: spec R2 and "Fixed path"; omp://marketplace.md ("Install version resolution tries catalog `version`, `.claude-plugin/plugin.json`, …", catalog first); packages/fr-omp-extension/src/release.ts:29-34; plugins/super-fr/hooks/lib/fr-isolation-decision.sh:388-417 (reads `$lib/../../.claude-plugin/plugin.json`, else `$lib/../VERSION`, i.e. `hooks/VERSION`)
scope: unsure whether omp needs plugin.json changed too; tagged in scope because the extra rewrite is what creates the VERSION work
omp takes the cache-path version from the catalog first. A catalog entry of `current` with plugin.json keeping the real release looks like it would give the fixed path with no change to release.ts and no VERSION file. If the disposable test showed plugin.json must say `current` as well, the spec should say so. It should also name VERSION's path: release.ts resolves paths relative to `hooks/pre`, while the shell library looks for `hooks/VERSION`.

<!-- fr:journal kind=finding scope=spec id=s5 created=2027-01-02T12:39:05+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The Risks section points to an "R7 check below" that does not exist

check: consistency
target: spec
evidence: spec "Risks" ("R7's check below covers it; if it does not, the notice must ask for a restart instead"); spec "## Verification" (strategy line only); "## Test Plan" (Nothing to walk)
scope: an internal contradiction in this spec about an unmeasured behaviour it depends on
Nothing below Risks checks whether `/reload keep` loads the new extension code from the unchanged path. R5, R6 and R7 all assume it does. The spec should name the check: the omp-stale-guard-notice row's scenario step, run before the notice text is fixed. It should also state the fallback as a decision: the notice asks for a restart, and R7's "goes away once reloaded" wording is adjusted to match.

<!-- fr:journal kind=finding scope=spec id=s6 created=2027-01-02T12:39:05+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Every row depends on a walk that CI skips, and nothing names CI tests for the parts that could run in CI

check: consistency
target: spec
evidence: spec "## Verification" ("there the scenario is skipped, and a skip is not proof"); acceptance.yaml (all five rows `verify: candidate`, `levels: {}`); existing seams tests/integration/test_install_sh.py and packages/fr-omp-extension/test/session.test.ts; sibling 2026-12/batch-consumer-ci-pin/spec.md:165-176 (per-row CI coverage)
scope: this change adds behaviour with no regression guard in CI, worse than it needs to be
Several pieces run fine without omp:
- release.ts reading VERSION first;
- the `reason: "reload"` check;
- the rules read at load;
- the release comparison;
- install.sh's copy, version rewrite, move detection and uninstall, which test_install_sh.py can cover with a stub omp, as it does for other harnesses.
The spec should name the CI tests that cover these, so a later change cannot silently break them between candidate walks.

<!-- fr:journal kind=finding scope=spec id=s7 created=2027-01-02T12:39:05+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · R9 (docs) sits in a candidate row, which a scenario cannot prove

check: consistency
target: spec
evidence: acceptance.yaml row omp-fixed-path-move (origin R3, R8, R9; "the omp page describes it"); spec Test Plan ("every requirement is proven … by the candidate walk"); sibling 2026-12/batch-consumer-ci-pin/spec.md:176 ("The explainer (R12) is checked by `fr docs check` and the `docs-accuracy` lens, not by a row")
scope: this change's own row and Test Plan claim
A candidate scenario installs and drives omp; it cannot check that docs/omp.md describes the fixed path, the notice and the recovery. The spec should take R9 out of the row and say it is checked by `fr docs check` and the docs-accuracy lens. The row then covers R3 and R8 only.

<!-- fr:journal kind=finding scope=spec id=s8 created=2027-01-02T12:39:05+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The Design shape leaves out the installer's one-time recovery message

check: consistency
target: spec
evidence: spec "## Design shape" (install.sh entries: build copy, marketplace remove/add/upgrade, --uninstall); spec "One-time move (R3)" ("the printed message … appears only on that install")
scope: the picture draws less than this change's Design describes
The install.sh part of the shape should add the printed recovery text, and the condition that prints it only on the move, beside the remove/add/upgrade entry.

<!-- fr:journal kind=finding scope=spec id=s9 created=2027-01-02T12:39:05+00:00 state=open review_scope=out -->
### s9 · finding [open] (reviewer: out of scope) · docs/reference/install.md's Uninstall section does not mention omp at all

check: codebase
target: spec
evidence: docs/reference/install.md:8 (covers scripts/install.sh); docs/reference/install.md:177-184 (lists Claude Code, OpenCode and Hermes removals, no omp)
scope: the omp gap predates this change; the docs gate will ask for an edit or a stamp when install.sh changes
R8 adds another path that uninstall removes (the omp copy). The install reference already lists what uninstall removes and leaves for every other harness, and names none of omp's entries. Adding one omp line there would keep both pages true.

<!-- fr:journal kind=review scope=spec id=spec-review created=2027-01-02T12:39:05+00:00 -->
### spec-review · review · independent spec review: 9 findings

verified:
- spec-journal decisions fixed-path-first (the test passed per discovery disposable-upgrade-test), old-guards-with-notice (R7; holding dispatches rejected under Not chosen) and scope-and-verification (five parts, A dropped, upstream proposal, `strategy: candidate`): all honoured
- scripts/install.sh:233-235 — MARKETPLACE_NAME derio-net--super-fr, MARKETPLACE_DIR, OMP_PLUGIN_ID
- scripts/install.sh:823-841 — the marketplace clone the omp copy would be built from
- scripts/install.sh:1255-1278 — omp section: marketplace add/update, then plugin upgrade/install
- scripts/install.sh:455-460 — omp --uninstall (plugin uninstall, marketplace remove)
- scripts/install.sh:859-888 — Claude Code's single `current` directory (gh#938), the approach the spec cites
- packages/fr-omp-extension/src/release.ts:29-34 — readRelease reads plugin.json, then package.json
- packages/fr-harness-core/src/marker.ts:213-240 — setReleaseSource; an unreadable release counts as ended
- packages/fr-omp-extension/src/index.ts:439-446 — session_shutdown detaches on every main-session shutdown
- packages/fr-omp-extension/src/index.ts:337,410-415 — rules cached inside the per-session factory
- packages/fr-omp-extension/src/index.ts:55-58 — PLUGIN_ROOT comes from the module's directory
- packages/fr-omp-extension/src/index.ts:406-409,429,463 — status refresh call sites
- packages/fr-harness-core/src/rules.ts:37-50 — a missing rules dir counts as no rules
- omp://marketplace.md — cache dir keyed by version; upgrade-all treats unequal non-semver versions as changed; a same-version reinstall replaces content; removing a marketplace does not uninstall its plugins; catalog version wins install resolution
- omp://extensions.md:674-735 — session_shutdown is a notification-only teardown (reason "reload" is not documented; the spec flags it as read from source and to be captured first)
- docs/omp.md:1-16 — exists and covers scripts/install.sh and packages/fr-omp-extension/**
- tests/scenarios/ — exists; omp-install.sh's exit-3 skip pattern matches the Verification note
- acceptance.yaml — rows link R1-R9
- "## Test Plan" heading exact; `Nothing to walk: <reason>` form; no rollout or after-merge section

<!-- fr:journal kind=discovery scope=spec id=plugin-json-names-directory created=2027-01-02T12:39:05+00:00 -->
### plugin-json-names-directory · discovery · plugin.json, not the catalog, names omp's plugin directory

omp 19.9.2, throwaway HOME, local marketplace source. Catalog `current` with plugin.json 2.0.0 installed to a 2.0.0 directory; catalog 2.0.0 with plugin.json `current` installed to `current`. omp's marketplace.md says the catalog version is tried first.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-02T12:39:05+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · raised by the spec review: sessions keep running old guards after an upgrade

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2027-01-02T12:39:05+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · raised by the spec review: the live walk is skipped in CI, so CI coverage of the rest matters

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2027-01-02T12:39:05+00:00 lens=docs-accuracy step=spec-review -->
### lens-docs-accuracy-1 · lens · raised by the spec review: R9 is checked by this lens, not by a row

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2027-01-02T12:39:05+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R3's first recovery path brings back agents but not fr's rules

R3 now puts `/reload keep` first as the way that restores everything, keeps the skill read for a session with no operator, and requires the message to say that subagents then run without fr's rules until a reload.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2027-01-02T12:39:05+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R7's notice is checked only when the status line refreshes, and that rarely happens mid-run

The comparison now runs in the main session's tool_result (any tool) and before_agent_start, and R7 says when the notice must appear.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2027-01-02T12:39:05+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Reading the rules once at module load drops the retry and can cache "no rules" for the whole process

The cache moves into createExtension, so the rulesDir option still works. Only a complete, non-empty read is kept; anything else is retried.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2027-01-02T12:39:05+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R2 sets plugin.json's version to `current` without saying why, and does not place VERSION

plugin.json has to say `current`: measured, it names the directory for a local source and the catalog does not (discovery plugin-json-names-directory), so that part of R2 stays and the spec now gives the reason. VERSION's place is now named: hooks/VERSION, which the shell library already reads as its fallback.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2027-01-02T12:39:05+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The Risks section points to an "R7 check below" that does not exist

Verification now names the scenario step that measures `/reload keep`, the plan runs it first, and Risks states the fallback: a restart replaces `/reload keep` in the notice, the message and the page.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2027-01-02T12:39:05+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Every row depends on a walk that CI skips, and nothing names CI tests for the parts that could run in CI

Verification now has a table naming the CI test for each part that needs no omp.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2027-01-02T12:39:05+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: R9 (docs) sits in a candidate row, which a scenario cannot prove

The spec now says fr docs check and the docs-accuracy lens check R9, also where the row mentions the page, and the Test Plan no longer claims the walk proves it. The row itself is unchanged, because the Orchestrator asked for the existing rows to be preserved.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2027-01-02T12:39:05+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The Design shape leaves out the installer's one-time recovery message

The Design shape now shows the recovery message, printed on the move only.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2027-01-02T12:39:05+00:00 state=open resolves=s9 out_of_scope=true -->
### s9-resolved · finding [out-of-scope] · resolves s9: docs/reference/install.md's Uninstall section does not mention omp at all

The install reference listed no omp removals before this change, so this change did not cause the gap.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2027-01-02T12:39:53+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  omp-fixed-path-move: none
  omp-reload-keeps-workspace: none
  omp-stale-guard-notice: none
  omp-subagents-keep-rules: none
  omp-upgrade-keeps-agents: none
row_kinds:
  omp-fixed-path-move: candidate
  omp-reload-keeps-workspace: candidate
  omp-stale-guard-notice: candidate
  omp-subagents-keep-rules: candidate
  omp-upgrade-keeps-agents: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=finding scope=spec id=s9-resolved-2 created=2027-01-02T18:04:21+00:00 state=open resolves=s9 tracked_by=https://github.com/derio-net/super-fr/issues/2436 -->
### s9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2436] · resolves s9: docs/reference/install.md's Uninstall section does not mention omp at all

Filed at deliver as https://github.com/derio-net/super-fr/issues/2436.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2027-01-02T18:43:38+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate walk proves the behaviour with a real omp before the merge, and the docs check and the docs-accuracy lens cover the page.

Reason: the step declares nothing to walk (recorded at deliver, R10)
