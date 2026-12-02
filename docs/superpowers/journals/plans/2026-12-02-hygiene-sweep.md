<!-- fr:journal-schema=4 -->
# Journal: 2026-12-02-hygiene-sweep

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-02T13:09:08+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the task is itself the consolidation; nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-02T13:09:08+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

the task is a rename; nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-02T13:09:08+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

test-only parametrize change; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-02T13:09:08+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the task is itself the consolidation onto parse_as_utc; nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-02T13:09:08+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

the task deletes the duplicate falsy list; nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-02T13:09:08+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

two-line change inside an existing except; nothing to restructure

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t7 created=2026-12-02T13:09:08+00:00 phase=1 -->
### no-refactor-p1-t7 · discovery · no-refactor-because P1.T7 (phase 1)

docs, docstrings and help text only; no code to restructure

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-02T13:15:30+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · docs/triage/README.md: 'That rest includes backlog/, issues/, board/' now follows 'Everything else stays out of the export', contradicting DURABLE_DIRS (phase 1)

docs/triage/README.md:30-33 versus fr/triage/state_sync.py:69-78.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-02T13:15:30+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · 01-fr-goal.md still says deleting/renaming `fr` or changing its `placement` stops the workspace; the switch is on fr-config (phase 1)

docs/explainers/01-fr-goal.md:1531; placement/drift.py _current reads quiet.read_switch (fr-config first).

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-02T13:15:30+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · _default_branch docstring copies remote_default_ref's three sources instead of pointing at its docstring (R11) (phase 1)

packages/fr/src/fr/artifacts/commit.py:178-181.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-02T13:15:30+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · The R4 plan_review glob is pinned by no test; a fixed list or an empty glob fails nothing (phase 1)

tests/unit/test_run_durability.py:111.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-02T13:15:30+00:00 phase=1 state=open review_scope=out -->
### p1-r5 · finding [open] (reviewer: out of scope) · placement/move.py and quiet.read_switch still name origin/fr as the switch in output and a docstring (phase 1)

placement/move.py:1275,1294 print 'switched: origin/fr says placement: ...'; placement/quiet.py:560-564 read_switch docstring says the settings are on origin/fr. Same stale-wording class as #1767, in code this change did not touch.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-02T13:15:30+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 4 in-scope findings fixed, 1 out of scope (phase 1)

Independent code reviewer read every changed module, test and doc against spec R1-R11 and the base clone's pre-change versions: R1-R3, R5-R8 met with behaviour unchanged where the spec says so (fail-closed journal readers untouched; R5 contracts kept; FR_SKIP_MIGRATION equivalent); new tests are real. Raised p1-r1..p1-r5; p1-r1..r4 fixed (README durable-set paragraph rewritten; explainer names fr-config's .fr/settings.yaml; docstring points at remote_default_ref only; test_the_guard_covers_every_plan_review_module, shown failing with the glob removed); p1-r5 out of scope.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-02T13:15:30+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: docs/triage/README.md: 'That rest includes backlog/, issues/, board/' now follows 'Everything else stays out of the export', contradicting DURABLE_DIRS (phase 1)

README paragraph rewritten: export copies only the durable set; the state ref carries those and more; drive-pages.json and dwell.json travel only in the state ref. The contradictory 'That rest' sentence is gone.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-02T13:15:30+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: 01-fr-goal.md still says deleting/renaming `fr` or changing its `placement` stops the workspace; the switch is on fr-config (phase 1)

01-fr-goal.md: deleting or renaming fr-config, or changing the placement in its .fr/settings.yaml, stops the workspace (drift.py reads quiet.read_switch).

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-02T13:15:30+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: _default_branch docstring copies remote_default_ref's three sources instead of pointing at its docstring (R11) (phase 1)

_default_branch step 1 now only points at remote_default_ref's docstring for its sources.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-02T13:15:30+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: The R4 plan_review glob is pinned by no test; a fixed list or an empty glob fails nothing (phase 1)

test_the_guard_covers_every_plan_review_module lists plan_review/ on disk independently and requires every module in the guard list (and __init__/checks to exist); fails with the glob removed.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-02T13:15:30+00:00 phase=1 state=open resolves=p1-r5 out_of_scope=true -->
### p1-r5-resolved · finding [out-of-scope] · resolves p1-r5: placement/move.py and quiet.read_switch still name origin/fr as the switch in output and a docstring (phase 1)

Stale origin/fr wording in placement/move.py output and quiet.read_switch's docstring predates this change; no member issue names it and this change did not touch those lines. Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-02T13:19:38+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · 01-fr-goal.md says deleting/renaming fr-config stops the workspace; before fr 9.2 quiet._read falls back to the old fr copy

docs/explainers/01-fr-goal.md:1531-1533; placement/quiet.py:219-224 (fallback), settings_cmd.py:188-190 (old copy written before 9.2).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-02T13:19:38+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · --quiet help says 'refused if origin has both'; it also refuses with only fr-config or a non-switch fr

commands/settings_cmd.py:55 versus :154-159, :172-181.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-02T13:19:38+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · 01-fr-goal.md's 'refuses and says how to finish' holds only before fr 9.2

docs/explainers/01-fr-goal.md:1463-1464; quiet.half_written returns None from 9.2 (quiet.py:437-438).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-02T13:19:38+00:00 state=open review_scope=out -->
### l-docs-accuracy-r4 · finding [open] (reviewer: out of scope) · init_quiet docstring says it refuses when origin has either branch; origin with only the old fr switch builds fr-config

commands/settings_cmd.py:127-128 (unchanged docstring) versus :149-153.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-02T13:19:38+00:00 state=open review_scope=out -->
### l-docs-accuracy-r5 · finding [open] (reviewer: out of scope) · quiet.read_switch docstring and unreachable() message still name origin/fr as the switch

placement/quiet.py:561-564 and :1257; the switch is origin/fr-config first. Overlaps p1-r5 (placement/move.py output).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-02T13:19:38+00:00 state=open review_scope=out -->
### l-docs-accuracy-r6 · finding [open] (reviewer: out of scope) · docs/triage/README.md still places the triage state directory at .fr/triage-state/<scope>/

docs/triage/README.md:3-5 and the regeneration recipe's build.py path; since S1 R17 it is ~/.cache/fr/triage/<scope>/ (fr/triage/state_home.py). Unchanged lines.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-02T13:19:38+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy, 3 in-scope findings fixed, 3 out of scope

One reviewer, docs-accuracy lens (rule-required for the docs page globs), over the whole diff from 6c5817d4: both quiet-placement passages against settings_cmd/quiet.py, the --quiet help, the changed docstrings, docs/triage/README.md against state_sync/state_ref, the five stamp-only pages, and the shape file (matches the code). Raised r1-r6; r1-r3 fixed in fd3a92b99 (stop rule and finish refusal bound to fr 9.2; help names every refusal); r4-r6 out of scope (unchanged text).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-02T13:19:38+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: 01-fr-goal.md says deleting/renaming fr-config stops the workspace; before fr 9.2 quiet._read falls back to the old fr copy

01-fr-goal.md: changing the placement in fr-config's .fr/settings.yaml, or from fr 9.2 deleting/renaming fr-config, stops the workspace; before 9.2 fr falls back to the old copy on fr until it is gone too.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-02T13:19:38+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: --quiet help says 'refused if origin has both'; it also refuses with only fr-config or a non-switch fr

--quiet help: refused if origin already has either branch, unless fr alone holds the old switch (then fr-config is built from it), or if this clone has a local one.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-02T13:19:38+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: 01-fr-goal.md's 'refuses and says how to finish' holds only before fr 9.2

01-fr-goal.md: the finish refusal is bounded to before fr 9.2; from 9.2 it refuses because origin already has fr-config.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-02T13:19:38+00:00 state=open resolves=l-docs-accuracy-r4 out_of_scope=true -->
### l-docs-accuracy-r4-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r4: init_quiet docstring says it refuses when origin has either branch; origin with only the old fr switch builds fr-config

init_quiet's docstring is unchanged by this change; the stale refusal wording predates it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-02T13:19:38+00:00 state=open resolves=l-docs-accuracy-r5 out_of_scope=true -->
### l-docs-accuracy-r5-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r5: quiet.read_switch docstring and unreachable() message still name origin/fr as the switch

read_switch's docstring and unreachable()'s message are unchanged lines; same class as p1-r5, filed with it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-02T13:19:38+00:00 state=open resolves=l-docs-accuracy-r6 out_of_scope=true -->
### l-docs-accuracy-r6-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r6: docs/triage/README.md still places the triage state directory at .fr/triage-state/<scope>/

README lines 3-5 and the recipe path are unchanged by this change; the S1 R17 move predates it.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved-2 created=2026-12-02T13:20:05+00:00 phase=1 state=open resolves=p1-r5 tracked_by=https://github.com/derio-net/super-fr/issues/1919 -->
### p1-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1919] · resolves p1-r5: placement/move.py and quiet.read_switch still name origin/fr as the switch in output and a docstring (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1919.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved-2 created=2026-12-02T13:20:15+00:00 state=open resolves=l-docs-accuracy-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1920 -->
### l-docs-accuracy-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1920] · resolves l-docs-accuracy-r4: init_quiet docstring says it refuses when origin has either branch; origin with only the old fr switch builds fr-config

Filed at deliver as https://github.com/derio-net/super-fr/issues/1920.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved-2 created=2026-12-02T13:20:26+00:00 state=open resolves=l-docs-accuracy-r5 tracked_by=https://github.com/derio-net/super-fr/issues/1921 -->
### l-docs-accuracy-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1921] · resolves l-docs-accuracy-r5: quiet.read_switch docstring and unreachable() message still name origin/fr as the switch

Filed at deliver as https://github.com/derio-net/super-fr/issues/1921.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved-2 created=2026-12-02T13:20:36+00:00 state=open resolves=l-docs-accuracy-r6 tracked_by=https://github.com/derio-net/super-fr/issues/1922 -->
### l-docs-accuracy-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1922] · resolves l-docs-accuracy-r6: docs/triage/README.md still places the triage state directory at .fr/triage-state/<scope>/

Filed at deliver as https://github.com/derio-net/super-fr/issues/1922.
