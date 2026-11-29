<!-- fr:journal-schema=4 -->
# Journal: 2026-11-28-s1-followups

<!-- fr:journal kind=decision scope=plan id=p1-movers-scope created=2026-11-28T10:01:21+00:00 phase=1 -->
### p1-movers-scope · decision · Movers read the old forms through a context scope, fr.config.movers.moving() (phase 1)

The migration reads the quiet placement through `outside_repo` -> `quiet._read`, the
same reader that must refuse an old-only switch past the gate (R4). R3 needs the
migration (and `fr settings init --quiet` creating fr-config from the old switch, whose
`refuse_repo_config` and `fr_message` read the placement too) to keep reading it. A
parameter could not reach those nested readers, so a ContextVar scope does:
`fr.config.movers.moving()` / `@mover`, applied to `plan_migrations`, `is_stale`,
`run_migrations`, `commit_migration`, the CLI-entry `ensure_artifacts_current`, and the
`settings init --quiet` path. Readers ask `transition.refuses_old_read()` (= refusing
and not moving); writers and the old-copy refusals ask `transition.keeps_old_copy()`.
`fr.config.movers` imports nothing of fr's, because `fr.config.transition` needs
`fr.settings` and importing it from `fr.artifacts.runner` closed an import cycle.
`space.old_path(root, kind)` is the mover helper for the plan-config readers in
`fr repos sync` and `fr repair` (plan P1.T2.S2).

<!-- fr:journal kind=discovery scope=plan id=p1-settings-paths-reads-no-config created=2026-11-28T10:01:21+00:00 phase=1 -->
### p1-settings-paths-reads-no-config · discovery · `fr settings paths` reads no configuration file, so it cannot be the exit-2 surface for an old plan-config (phase 1)

Plan P1.T2.S1 asked that `fr settings paths` exit 2 with only the old plan-config
present. `paths_answers` prints `config_kind_path` locations and never calls
`located`; making it refuse would also break `validate-plans.sh`, which falls back to
the repo literals on a paths refusal and is to read `FR_OLD_PATHS_ENDED` from it
(phase 2). The old plan-config's only readers are movers (repos sync, repair, the
migration). The CLI exit-2 test therefore uses a reader command, `fr models resolve`,
over an old `docs/superpowers/models.yaml`; `located(root, "plan-config")` and
`located(root, "profiles")` raising TransitionError are pinned directly.

<!-- fr:journal kind=discovery scope=plan id=p1-init-on-a-complete-new-switch created=2026-11-28T10:01:21+00:00 phase=1 -->
### p1-init-on-a-complete-new-switch · discovery · Past the gate `fr settings init` on a new switch with no old copy refuses as already initialised, not with a half-written refusal (phase 1)

Plan P1.T3.S1 said init --quiet/--stealth on a repo holding the new switch and no old
copy "succeed". Past the gate that repo is fully initialised, so init gives its usual
"origin already has `fr-config`" / "never overwrites" refusal (exit 2) and never the
half-written refusal naming `fr settings sync`; a fresh repo's init succeeds and writes
only the new file. The tests pin that.

<!-- fr:journal kind=discovery scope=plan id=p1-shipped-commands-traceback created=2026-11-28T10:01:21+00:00 phase=1 -->
### p1-shipped-commands-traceback · discovery · `fr workflow check --all` and `fr verification list/check --all` let a resolver error escape as a traceback (phase 1)

The spec assumed each kind's commands already map their error to exit 2. `lenses list`
did; `workflow check --all` (discovery) and `verification list`/`check --all` did not:
a WorkflowError/StrategyError from the shipped-dirs walk exited 1 with a traceback.
Both now print the error and exit 2 (R6).

<!-- fr:journal kind=decision scope=plan id=p1-s1-open-mark created=2026-11-28T10:01:21+00:00 phase=1 -->
### p1-s1-open-mark · decision · An `s1_open` mark pins a module of S1 transition-behaviour tests to the pre-9.2 side (phase 1)

`tests/conftest.py::_s1_transition_side` drops any inherited `FR_OLD_PATHS` from every
test and, for a test marked `s1_open` (registered in pyproject), monkeypatches
`fr.config.transition.refusing` to False; a test that wants the ended side patches it
itself afterwards. Applied to the modules that test the transition itself:
test_config_legacy_paths, test_config_legacy_by_tip, test_migration_config_kinds,
test_placement_quiet, test_settings_quiet, test_settings_stealth, test_config_change_pr,
test_placement_stealth_writes (plus test_shipped_defaults_resolve's own `clean`
fixture). With fr.__version__ forced to 9.2.0 in process (a local -p plugin), those
modules and this phase's new tests pass: 222 passed. The mark cannot reach an `fr`
subprocess.

<!-- fr:journal kind=finding scope=plan id=p1-old-form-fixtures-red-at-9-2 created=2026-11-28T10:01:21+00:00 phase=1 state=open review_scope=in -->
### p1-old-form-fixtures-red-at-9-2 · finding [open] (reviewer: in scope) · About 58 more test modules build fixtures in old forms and turn red once fr is 9.2 (R10) (phase 1)

Run with the gate ended (FR_OLD_PATHS=refuse, before the conftest started dropping it)
over the 111 test files that name an old form, 755 tests failed or errored in 66
files. The eight transition modules above are now pinned; the rest are ordinary tests
whose fixtures happen to use an old form, so they are not transition-behaviour tests
and should move their fixtures to the new forms rather than be pinned: a quiet repo
built from the old switch only (`push_fr_branch` / `_quiet`, ~200 failures:
test_run_cli 237, test_isolation 115, test_run_binding_guard, test_run_workspace,
test_usage_capture, test_placement_quiet_up, test_placement_move*, ...), a repo
workflow at `docs/superpowers/workflows` (58), profiles at
`.devcontainer/fr-profiles.yaml` (25: test_tracking_none, test_services_resolve,
test_init_scaffold, test_migration_profiles_services, ...), `docs/superpowers/models.yaml`
and `verifications`, and the per-kind FR_SHIPPED_*_DIR sites (#1700, already phase 4's
P4 task with its tripwire). No phase of the plan owns the old-form fixture rewrite;
until it lands a release into 9.2 turns these red. Reproduce: a pytest plugin that sets
`fr.__version__ = "9.2.0"`, run with `-p`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-28T10:01:21+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the gate is one new module of three small functions and two error classes; nothing pre-existed to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-11-28T10:01:21+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the change is one early refusal and a constant help line in sync_cmd, plus a regenerated block; nothing to simplify

<!-- fr:journal kind=discovery scope=plan id=p1-fr-ended-option created=2026-11-28T13:09:01+00:00 phase=1 -->
### p1-fr-ended-option · discovery · pytest --fr-ended runs the suite past S1's gate; a test of the old forms is marked s1_open or s1_open_subprocess (phase 1)

tests/conftest.py adds `--fr-ended`: every test not marked `s1_open` runs with `fr.__version__` patched to 9.2.0 and `FR_OLD_PATHS=refuse` in the environment (so an fr subprocess is past the gate too); an `s1_open` test keeps its in-process gate open but gets the same environment, so one that drives an fr subprocess on the open side shows up and is marked `s1_open_subprocess` (skipped once the gate has ended or under --fr-ended). Proof run for review fix p1-old-form-fixtures-red-at-9-2: `uv run pytest tests -q --no-cov -n 6 -p no:randomly --fr-ended` gave 43 failed, 96 errors in 23 files, 19968 passed (1:42:53); those files were fixed and rerun on both sides (with and without --fr-ended) until green. Helpers: tests/unit/test_placement_quiet.push_quiet_switch / quiet_repo_both (both switches in step), tests/unit/config_paths.profiles_file, tests/unit/shipped_env.defaults_root (FR_SHIPPED_DEFAULTS_DIR for a flat per-kind dir). For phase 4: the scenario work can force the ended side the same way (FR_OLD_PATHS=refuse), and the per-kind FR_SHIPPED_*_DIR test sites already moved (only tests/unit/test_shipped_defaults_resolve.py and tests/unit/test_run_evidence_walk.py's literal string still name them), so the R14 tripwire should pass as soon as it lands.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-28T14:22:41+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · fr migrate artifacts reads the old switch before its mover scope opens (phase 1)

`migrate_cmd.py:203` calls `require_migrated_layout` (`common.py:94` -> `quiet._read`) outside
`transition.moving()`, so past the gate a repo whose switch is only the old one is refused and told
to run the command it is running. The other movers (`fr repair`, `fr repos sync`) had the same shape.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-28T14:22:41+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · past the gate the settings-location stamp stays 1, so every command is refused (phase 1)

`config/migrate.py:216-226` stamps the old switch 2 only while its bytes equal the fr-config copy. Past
the gate the old copy is never rewritten, so after the first fr-config change the stamp stays 1,
`_create_space` refuses (`config_migration.py:215-222`) and `trigger.py:757-770` refuses every command.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-28T14:22:41+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · docstrings still promise the old settings copy without 'before fr 9.2' (phase 1)

`space.py:279-282`, `settings_cmd.py:63-66, 122-126, 249-253` and the user-facing
`config_migration.py:231-232` description promise the old copy is kept in step with no qualifier (R4).

<!-- fr:journal kind=review scope=plan id=p1-review-1 created=2026-11-28T14:22:41+00:00 phase=1 -->
### p1-review-1 · review · phase 1 review: three in-scope findings (p1-r1, p1-r2, p1-r3), all fixed (phase 1)

Reviewer ab27c72758b4ecafc (feature-dev:code-reviewer, claude-opus-5-5) reviewed the phase 1 diff
044bc18ee..0ad25840b against R1-R6 and R10. Findings p1-r1, p1-r2, p1-r3, all in scope. It suggested
the errors lens, already on the feature. The open implement-phase finding
p1-old-form-fixtures-red-at-9-2 was fixed in the same round.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-28T14:22:41+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: fr migrate artifacts reads the old switch before its mover scope opens (phase 1)

9f66412c9: `fr migrate artifacts`, `fr repair` and `fr repos sync` open the mover scope at their CLI
entry; `ensure_space` is a mover (421b9b5a6). CliRunner tests on the ended side in
tests/unit/test_config_space_transition.py.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-28T14:22:41+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: past the gate the settings-location stamp stays 1, so every command is refused (phase 1)

421b9b5a6: past the gate `settings_stamp` counts the old switch as current once fr-config holds a
settings file. Test in tests/unit/test_settings_old_copy_transition.py, red with the fix stashed.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-28T14:22:41+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: docstrings still promise the old settings copy without 'before fr 9.2' (phase 1)

421b9b5a6: the docstrings and the settings-location description say "before fr 9.2", with a test.

<!-- fr:journal kind=finding scope=plan id=p1-old-form-fixtures-red-at-9-2-resolved created=2026-11-28T14:22:41+00:00 phase=1 state=fixed resolves=p1-old-form-fixtures-red-at-9-2 -->
### p1-old-form-fixtures-red-at-9-2-resolved · finding [fixed] · resolves p1-old-form-fixtures-red-at-9-2: About 58 more test modules build fixtures in old forms and turn red once fr is 9.2 (R10) (phase 1)

c99c4a13d, 3270370a6, e94edc898: fixtures moved to the new forms, old-form behaviour tests marked
s1_open / s1_open_subprocess, and `pytest --fr-ended` (tests/conftest.py) runs the suite past the gate.
The --fr-ended run found 139 red in 23 files; those files then passed on both sides (discovery
p1-fr-ended-option). CI on 1da6bd65c: all seven test shards green (docs-check red until phase 4).

<!-- fr:journal kind=decision scope=plan id=p2-version-sources created=2026-11-28T16:39:05+00:00 phase=2 -->
### p2-version-sources · decision · Each reader reads its own release, and an unreadable one is ended (phase 2)

The shell library finds itself through `BASH_SOURCE` (`FR_DECISION_LIB_DIR`) and reads
`$lib/../../.claude-plugin/plugin.json`'s `"version"` line, else `$lib/../VERSION`, with a
plain read loop (no parser, no subprocess, so a stripped PATH cannot change the answer);
no parseable major.minor is ended. marker.ts reads `VERSION` beside the module, and in
the source tree falls back to `../package.json` only when its `name` is
`@derio-net/fr-opencode-plugin`: a delivered plugin's parent is OpenCode's config dir,
whose own package.json must never count. Without that fallback this repo's own OpenCode
sessions (`.opencode/plugins/fr-isolation-required.ts` re-exports the source tree) would
read as ended today. `FR_OLD_PATHS=refuse` ends every reader; no value extends one.
`validate-plans.sh` takes `FR_OLD_PATHS_ENDED` from `fr settings paths --shell`; an
absent key (no fr, a failing fr, an fr too old to print it) is ended. The key is printed
only inside a git repo (outside one the output stays `FR_PLACEMENT=none` alone).

<!-- fr:journal kind=decision scope=plan id=p2-old-only-switch-text created=2026-11-28T16:39:05+00:00 phase=2 -->
### p2-old-only-switch-text · decision · Past the end an old-only switch reads as a fail-closed text, whatever it says (phase 2)

R8 says an old-only quiet switch stays fr-enabled and is never a write target. Both
engines return the text `placement: only the old switch` without reading the old blob,
which `_fr_switch_enabled` / `switchEnabled` call fr-enabled and never canonical quiet.
So an old-only switch saying `placement: repo` is ALSO fr-enabled past the end (new
shared case `old-only-repo`): the Python side refuses an old-only switch whatever it
says (R4), and the gate fails closed to match rather than read a file the transition
has stopped trusting. When the new switch exists the old one is ignored (no differing
state, no note).

<!-- fr:journal kind=decision scope=plan id=p2-side-forced-hook-tests created=2026-11-28T16:39:05+00:00 phase=2 -->
### p2-side-forced-hook-tests · decision · Hook and plugin tests pin a side by the version source they read (phase 2)

`tests/unit/hooks_tree.py` copies the shipped hook tree under a chosen layout (`claude`
with a plugin.json, `hermes` with VERSION, `none`) and version; `open_hooks()` is one
process-wide 9.1.0 copy, `side_env()` drops an inherited `FR_OLD_PATHS`. The old-form
modules (test_isolation_decision_core, test_hooks_isolation_required,
test_hermes_isolation_hook_edits) drive the 9.1.0 copy and drop `FR_OLD_PATHS` in an
autouse fixture, so they pass with and without `--fr-ended` and will not turn red when
plugin.json moves to 9.2. The shared switch cases carry an `ended` answer each and run
on both sides in both engines. The bun suite preloads `test/setup.ts`
(`bunfig.toml`), which points marker.ts at a 9.1.0 VERSION via `setVersionDir`; the
transition tests point it at their own fixtures.

<!-- fr:journal kind=discovery scope=plan id=p2-docs-for-phase-4 created=2026-11-28T16:39:05+00:00 phase=2 -->
### p2-docs-for-phase-4 · discovery · Pages and rules that describe the old forms without "before fr 9.2" (phase 4) (phase 2)

Still true today, false once fr is 9.2: `plugins/super-fr/rules/fr-isolation-required.md`
(step 5 and the Escapes list: `.fr-isolation-allow` read while `.fr/isolation-allow` is
absent) and its manual mirror `.claude/rules/fr-isolation-required.md`;
`docs/explainers/fr-isolation.md`, `docs/reference/hermes.md`,
`docs/reference/dispatch-lifecycle.md` and `docs/explainers/01-fr-goal.md` name the old
allowlist, `fr settings sync` or the validator. `docs/reference/hermes.md` could also
name the `VERSION` file `fr hermes install` now writes. Left for phase 4's docs pass.

<!-- fr:journal kind=discovery scope=plan id=p2-gate-literal-test-order created=2026-11-28T16:39:05+00:00 phase=2 -->
### p2-gate-literal-test-order · discovery · The R9 literal-agreement test was written after the literals, so it passed first time (phase 2)

P2.T4.S1's `test_the_gate_literals_agree` and `test_the_gate_is_the_minor_after_s1s_release`
were written after Tasks 2 and 3 had added `FR_REFUSE_FROM=9.2` and `REFUSE_FROM = [9, 2]`,
so they were never seen red; the validator tests of the same step were (3 failed before
GREEN). The literal regexes require each value exactly once with its `fr-refuse-from`
tag, so a drift or a second copy fails them.

<!-- fr:journal kind=discovery scope=plan id=p2-fast-tier-legacy-validator-tests created=2026-11-28T16:39:05+00:00 phase=2 -->
### p2-fast-tier-legacy-validator-tests · discovery · The fast tier caught three open-side validator tests that relied on "no fr reads the old file" (phase 2)

`uv run pytest --fr-scope origin/main -n 6 -q --no-cov` (1:26:04 on a host at load ~100):
3 failed, 20149 passed, 130 skipped. The three were
tests/unit/test_config_legacy_paths.py's `test_validate_plans_reads_the_old_plan_config_with_a_notice`
and `test_validate_plans_ignores_the_old_plan_config_under_quiet_and_stealth[quiet|stealth]`:
with no fr, or a stub fr that printed no `FR_OLD_PATHS_ENDED`, the validator now counts
the transition as ended (R7). They now give the validator a stub fr printing
`FR_OLD_PATHS_ENDED=0`, the validator's own version source, so they stay on the open
side whatever fr's version; the module passes with and without `--fr-ended`. The other
v-r2 tests there (no fr beside a configuration branch) hold on both sides unchanged.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-28T16:39:05+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

three one-line additions (a key in paths_answers, a VERSION write after the copytree, a jq line in the delivery script); nothing to simplify

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-11-28T16:39:05+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the end is one new function beside the switch locations and three guarded branches in the readers it changes; the old-form tests moved to a shared 9.1.0 hook-tree helper rather than gaining per-module copies

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-11-28T16:39:05+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

marker.ts mirrors the shell library one-for-one (same guard points, same fail-closed text); nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-11-28T16:39:05+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

the validator change is one key read and one branch; restructured the branch once in GREEN (an if around the old case) instead of overloading FR_PLACEMENT_SEEN

<!-- fr:journal kind=decision scope=plan id=p2-old-only-switch-reads-its-text created=2026-11-28T16:51:04+00:00 phase=2 decided_by=agent -->
### p2-old-only-switch-reads-its-text · decision · Past the end an old-only switch is fr-enabled only when its text would be; supersedes p2-old-only-switch-text (phase 2)

Supersedes p2-old-only-switch-text (review p2-r1). The spec's design §C and plan step P2.T2.S2 keep fr-enabled only an old-only switch NAMING QUIET; failing closed on any old-only switch made a plain repo with an unrelated `fr` branch holding a root settings.yaml (`placement: repo`, or no placement line) fr-enabled at 9.2, denying every base-clone edit in it. Both engines now read the old blob in the ended branch and feed it to `_fr_switch_enabled` / `switchEnabled` for the enabled answer only: a text that would be enabled (quiet, or a spelling that fails closed) becomes the non-canonical `placement: only the old switch`, so it is never quiet and its worktrees are never write targets (R8); any other text is returned as is and the repo is not fr-enabled. Shared cases: `old-only-repo` ended.enabled is false, new `old-only-no-placement`; `old-only-quiet` keeps ended (read, enabled, not quiet).

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-28T17:57:45+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · past the gate an old-only origin/fr:settings.yaml made a repo fr-enabled whatever it said (phase 2)

`fr-isolation-decision.sh:466-469` and `marker.ts:304` set an "old switch only" sentinel without
reading the old blob, so a repo whose `fr` branch held `placement: repo`, or no placement line, was
fr-enabled from 9.2 and every base-clone edit was denied. Design §C and P2.T2.S2 enable only an
old-only switch naming quiet. The fixture `old-only-repo` pinned the wrong answer.

<!-- fr:journal kind=review scope=plan id=p2-review-1 created=2026-11-28T17:57:45+00:00 phase=2 -->
### p2-review-1 · review · phase 2 review: one in-scope finding (p2-r1), fixed (phase 2)

Reviewer a892fc22662781cee (feature-dev:code-reviewer, claude-opus-5-5) read the phase 2 diff
113c98eb6..6dae01f against R7-R9. It found fail-closed version reading in all three engines, each
delivered hook copy finding its version source, RC spellings compared alike in bash, TS and Python, and
tests pinned to a side. One finding, p2-r1. Observation not raised: `fr hermes install` stamps the
CLI's version, as the spec asks, not the copied tree's.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-28T17:57:45+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: past the gate an old-only origin/fr:settings.yaml made a repo fr-enabled whatever it said (phase 2)

7be7f80e1: the ended branch reads the old blob and judges it with `_fr_switch_enabled` /
`switchEnabled` for the enabled answer only; it is never quiet, so R8 holds. Fixture `old-only-repo`
now expects ended.enabled false, new case `old-only-no-placement`; eight tests red before the fix
(Python and bun). Superseding decision p2-old-only-switch-reads-its-text (8750950cc). Fast tier after:
20158 passed, 0 failed.

<!-- fr:journal kind=decision scope=plan id=p3-argv-guard-helpers-in-space created=2026-11-28T19:36:30+00:00 phase=3 -->
### p3-argv-guard-helpers-in-space · decision · The segment pattern, config_relpath and cli_step_refusal live in fr.config.space (phase 3) (phase 3)

test_tripwire_config_space forbids a `.fr/` literal outside fr.config.space, so
`FR_SEGMENT`, `holds_segment`, `config_relpath` and `cli_step_refusal` are defined
there; walk.py and run_cmd.py (whose module budget is tight) only call them. The walk
renders every install and scenario element with the checkout's values before
anything runs (`_guard_elements`), refuses a non-path `.fr/` form, and
`render_template` converts each config path element, argv[0] included and absolute
ones under the repo too, to the exported tip's file.

<!-- fr:journal kind=discovery scope=plan id=p3-r13-pinned-green-first-run created=2026-11-28T19:36:30+00:00 phase=3 -->
### p3-r13-pinned-green-first-run · discovery · S1's whole-manifest guard already behaved as R13 states (phase 3) (phase 3)

The four R13 pin tests (workflow and strategy, enforced tip vs checkout copy, free-plan
403 gives the shipped manifest) passed on first run: no gap in fr.config.degraded.

<!-- fr:journal kind=discovery scope=plan id=p3-docs-for-phase-4 created=2026-11-28T19:36:30+00:00 phase=3 -->
### p3-docs-for-phase-4 · discovery · Pages naming the walk argv or cli steps may need a line (phase 3) (phase 3)

docs/verification-strategies.md and docs/explainers/01-fr-goal.md mention
`.fr/candidate-install`; under quiet/stealth every config path element of a walk argv
now runs from the exported tip and any other `.fr/` form (`--x=.fr/y`) is refused,
and a `kind: cli` `run:` holding a `.fr/` segment is refused (exit 2) there. Phase 4
owns the docs.

<!-- fr:journal kind=decision scope=plan id=p3-guard-hardening created=2026-11-28T19:36:30+00:00 phase=3 -->
### p3-guard-hardening · decision · The .fr guards judge spelling and resolution, not the literal `.fr/` (phase 3) (phase 3)

A security review of the first cut found `cd .fr && x`, `".fr"/x`, `sh .FR/x` and a
symlink to `.fr` slipping past a pattern that wanted `.fr/` literally and a normpath
that followed nothing. FR_SEGMENT now matches `.fr` before `/`, whitespace, an operator
or the end, on text with quotes and backslashes dropped and case folded; config_relpath
resolves the element against the resolved root (symlinks, `..`), folds the first
component's case (always, which only sends more elements to the tip) and counts the
directory itself. The guard is a spelling guard for a reviewed manifest, not a sandbox
against an obfuscated one: the spec says so and leaves that to review of the
configuration branch.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-11-28T19:36:30+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

the guard reuses the existing _program/_protected path; the shared segment helpers went straight into fr.config.space, nothing left to simplify

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-11-28T19:36:30+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

one early refusal through a helper in fr.config.space; run_cmd.py gained five lines

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-28T20:43:31+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · the walk's pre-run guard rendered argv without {scenario}, so a row's scenario was judged after the install (phase 3)

`_guard_elements` (walk.py:384-385) rendered the templates with repo values only; a row scenario holding
or resolving into `.fr` was judged in `render_template` (:566-568), after the install ran (:545),
breaking R11's "refused before anything runs".

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-11-28T20:43:31+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · FR_SEGMENT missed `.fr` before `:`, `,` and `}` (phase 3)

`PATH=.fr:$PATH tool` (cli step), argv `PATH=.fr:/usr/bin` and `{a,.fr}/x` passed both guards
(space.py:90).

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-11-28T20:43:31+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · an element linked into the real config checkout was neither mapped to the tip nor refused (phase 3)

`config_relpath` (space.py:124-143) judged elements against the product root only, so a product
symlink into the fr-config worktree's `.fr` (quiet) or the stealth config clone ran the unreviewed
checkout's file.

<!-- fr:journal kind=review scope=plan id=p3-review-1 created=2026-11-28T20:43:31+00:00 phase=3 -->
### p3-review-1 · review · phase 3 review: three in-scope findings (p3-r1..r3), all fixed (phase 3)

Reviewer ad9a48981714cceff (feature-dev:code-reviewer, claude-opus-5-5) read the phase 3 code
(b74f9ed..95572f4) against R11-R13 and the threat-model sentence. Checked sound: `./.fr`, `..`
traversal, trailing slashes, `.FR`, symlinked-root absolute forms, `.fr/../x` cannot escape the tip,
NUL/long inputs, no false positives on `my.fr`/`.free`/URLs, the R12 refusal precedes `run_step`, R13
pins. Known residue after the fixes, left to the security lens under the threat model: a shell
parameter expansion such as `${x:-.fr}/y` is not matched (`-` is a name character in the pattern's
start class), and the stealth config-clone link case shares the quiet code path but has no own test.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-28T20:43:31+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: the walk's pre-run guard rendered argv without {scenario}, so a row's scenario was judged after the install (phase 3)

c730827fc: `_guard_elements`/`_protected` take the rows and render the scenario template per row before
the install. Red first: test_a_row_scenario_holding_a_config_segment_is_refused_before_the_install,
test_a_row_scenario_resolving_into_the_config_space_asks_protection_before_the_install.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-11-28T20:43:31+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: FR_SEGMENT missed `.fr` before `:`, `,` and `}` (phase 3)

c730827fc: the lookahead accepts `:`, `,` and `}`. Red first: test_the_segment_ends_at_a_colon_comma_or_brace;
test_a_lookalike_before_a_colon_is_no_segment keeps `my.fr:x` passing.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-11-28T20:43:31+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: an element linked into the real config checkout was neither mapped to the tip nor refused (phase 3)

c730827fc: `config_relpath` also judges the resolved path against the config checkout
(`config_space(root).dir`) and maps a match to `.fr/<rest>` on the tip. Red first:
test_an_element_through_a_link_into_the_fr_config_worktree_is_mapped_to_the_tip,
test_config_relpath_maps_the_config_checkouts_own_path. Fast tier after: 20206 passed, 0 failed.

<!-- fr:journal kind=discovery scope=plan id=p4-tripwire-green-on-arrival created=2026-11-28T22:08:49+00:00 phase=4 -->
### p4-tripwire-green-on-arrival · discovery · The R14 tripwire was green the moment it landed, so it was proven red on a planted violation (phase 4)

Phase 1 (p1-fr-ended-option) had already moved every per-kind FR_SHIPPED_*_DIR test site
to tests/unit/shipped_env.defaults_root, so P4.T2.S2 had nothing left to move. The plan's
"fails today, listing the ~20 files" no longer held. tests/unit/test_tripwire_shipped_env.py
was seen red by appending `os.environ["FR_SHIPPED_LENSES_DIR"] = "x"` to
tests/unit/test_run_evidence_walk.py (the failure named the file and line), then green once
the plant was removed. The allowlist holds the three files the plan names plus the tripwire
itself (its own test strings name the variables); the transcript fixture directory is exempt.
A `NAME=` inside a Python string (test_run_evidence_walk's refused walk argv) is not an
assignment: the shell-inline form counts only in .sh files.

<!-- fr:journal kind=decision scope=plan id=p4-config-homes-ended-side created=2026-11-28T22:08:49+00:00 phase=4 -->
### p4-config-homes-ended-side · decision · config-homes.sh asserts its candidate's gate side; the ended run is a second test (phase 4)

config-homes.sh reads FR_OLD_PATHS_ENDED from `fr settings paths --shell` and takes the
pre-9.2 behaviour when 0 and the refusal when 1: a per-kind variable is refused (exit 2,
naming FR_SHIPPED_DEFAULTS_DIR), an old-only quiet switch refuses `fr isolation up` naming
the migration (so the ended side runs the explicit `fr migrate artifacts --yes` first, a
mover, then continues), and after a direct push to fr-config readers read the new switch
alone and `fr settings sync` exits 2. tests/conftest.py drops an inherited FR_OLD_PATHS
from every test, so `_scenario` takes extra env and `test_config_homes_past_the_gate`
runs the same script with FR_OLD_PATHS=refuse. Both sides pass (open: test_config_homes;
ended: test_config_homes_past_the_gate and a direct run).

<!-- fr:journal kind=decision scope=plan id=p4-s1-followups-scenario created=2026-11-28T22:08:49+00:00 phase=4 -->
### p4-s1-followups-scenario · decision · s1-followups.sh forces the ended side and covers the four rows (phase 4)

tests/scenarios/s1-followups.sh exports FR_OLD_PATHS=refuse and asserts FR_OLD_PATHS_ENDED=1.
It covers, against the installed candidate: an old models file and an old profiles file
refused naming the new home and the migration, a per-kind variable refused for each of the
three kinds, the migration still moving them; under quiet an old-only switch refused naming
the migration and no `settings sync`, the migration leaving fr:settings.yaml byte for byte,
`settings init --quiet` writing fr-config and no `fr` branch, `settings sync` exit 2; the
candidate's hook library denying an edit only the old allowlist allowed, allowing one
.fr/isolation-allow names, keeping an old-switch-only repo gated; validate-plans.sh ignoring
the old plan-config and naming the migration; under quiet with the captured enforced rules, a
walk running a `.fr/` scenario helper from the fetched tip (fr-config-tip-* path, never the
checkout) and `fr run advance` refusing a cli step naming `.fr/`. Stealth is covered by unit
tests only. The acceptance rows moved to `ci` with the unit and integration refs.

<!-- fr:journal kind=discovery scope=plan id=p4-owed-key-issue created=2026-11-28T22:08:49+00:00 phase=4 -->
### p4-owed-key-issue · discovery · The R17 owed entry is keyed on issue derio-net/super-fr#1698 (phase 4)

`fr journal add --kind owed` needs an `owed_key` body line (what/why/how/owed_key). The
spec says the entry is filed at deliver, and no Test Plan step or row owes the removal, so
the key is the batch's docs-and-scenarios issue (precedent: s1-refuse-old-paths, #1653, in
the S1 plan journal). The entry is s1-remove-transition-code in the spec journal, committed
as b102159. Retarget its key at deliver if the filed issue differs.

<!-- fr:journal kind=discovery scope=plan id=p4-docs-claims created=2026-11-28T22:08:49+00:00 phase=4 -->
### p4-docs-claims · discovery · Pages edited for the 9.2 end, with their writing-standard result (phase 4)

Edited: plugins/super-fr/rules/fr-isolation-required.md (and the generated OpenCode and Hermes
copies, plus the hand-kept .claude/rules mirror), AGENTS.md (fr/config and shipped-defaults
paragraphs), docs/explainers/fr-isolation.md, docs/reference/{hermes,dispatch-lifecycle,
workflow-shapes}.md, docs/verification-strategies.md. Stamp-only: install.md, review-lenses.md,
fr-progress.md, fr-exit-gates.md. `fr docs check --base origin/main` exits 0 (33 pages
current). scripts/check-writing-standards.sh against the pinned blog-craft: WRITING STANDARD
OK, warnings only (none new on a line this phase added that the checker rates a FAIL).
A review stamp may not hold a colon followed by a space: it makes the front matter unreadable
YAML (the page falls out of README's link table until fixed).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-11-28T22:08:49+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

default_manifest() replaced one constant and one call site; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-11-28T22:08:49+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

the per-kind sites had already moved to tests/unit/shipped_env.defaults_root in phase 1, so there was no duplicated tmp-tree builder to extract

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t4 created=2026-11-28T22:08:49+00:00 phase=4 -->
### no-refactor-p4-t4 · discovery · no-refactor-because P4.T4 (phase 4)

documentation and one owed entry; no code to simplify

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-11-28T22:45:54+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · the FR_SHIPPED_*_DIR tripwire missed wrapped, keyword, setdefault and shebang-script spellings (phase 4)

`test_tripwire_shipped_env.py:30-38,80` scanned line by line, so a ruff-wrapped `setenv(`,
`dict(os.environ, NAME=...)`, `os.environ.update(NAME=...)`, `setdefault(...)` and extension-less fixture
scripts under `tests/scenarios/fixtures/*/bin/` were not seen (R14).

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-11-28T22:45:54+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · workflow-shapes.md and verification-strategies.md still described the old directories with no 9.2 qualifier (phase 4)

`docs/reference/workflow-shapes.md:105-107` and `docs/verification-strategies.md:48-49` said the old
`docs/superpowers/{workflows,verifications}/` dirs are read with a notice; from 9.2 `space.legacy`
refuses (space.py:487-490) (R16).

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-11-28T22:45:54+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · docs/explainers/fr-init.md described the old fr-profiles.yaml path with no 9.2 qualifier (phase 4)

`fr-init.md:51-53` said scaffold adds to `.devcontainer/fr-profiles.yaml` until migrated; from 9.2
scaffold refuses via `located` (scaffold.py:756, isolation/types.py:582, space.py:490) (R16).

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-11-28T22:45:54+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · test_config_homes_past_the_gate could pass on the open side (phase 4)

`config-homes.sh:78-79` accepted ENDED 0 or 1, so the past-the-gate run passed even if
FR_OLD_PATHS=refuse stopped ending the gate.

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-11-28T22:45:54+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · s1-followups.sh pinned the R12 refusal only by grepping `touch` and `.fr/` (phase 4)

`s1-followups.sh:261-263` would pass on any exit-2 refusal; the `cli_step_refusal` text
(space.py:117-118) was not checked.

<!-- fr:journal kind=review scope=plan id=p4-review-1 created=2026-11-28T22:45:54+00:00 phase=4 -->
### p4-review-1 · review · phase 4 review: five in-scope findings (p4-r1..r5), all fixed (phase 4)

Reviewer acf6bc9c89ac55adb (feature-dev:code-reviewer, claude-opus-5-5) read the phase 4 files
(b422b65..0965dfe) against R10's scenario parts and R14-R17. Checked sound: R15's call-time home and its
test, the R17 owed entry, every acceptance level ref names an existing file, the AGENTS.md claims, the
refusal texts the scenarios grep, the tripwire's allowlist. Five findings, all in scope.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-11-28T22:45:54+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: the FR_SHIPPED_*_DIR tripwire missed wrapped, keyword, setdefault and shebang-script spellings (phase 4)

cdb054909: `.py` files are judged by their syntax tree, the rest by whole-text patterns; `setdefault`,
`NAME=` keywords and `#!` scripts are covered, each spelling added to
test_the_scan_sees_every_way_of_setting_one (the old scanner missed all five), plus a shebang test.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-11-28T22:45:54+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: workflow-shapes.md and verification-strategies.md still described the old directories with no 9.2 qualifier (phase 4)

3d890ce4c: both sentences say "before fr 9.2" and that from 9.2 the command exits 2 naming
`fr migrate artifacts --yes`. `fr docs check --base origin/main`: current (33 pages).

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-11-28T22:45:54+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: docs/explainers/fr-init.md described the old fr-profiles.yaml path with no 9.2 qualifier (phase 4)

3d890ce4c, cfddaf70e, beb9b80ca: fr-init.md qualified the same way, plus `docs/ops.md`'s older profiles
file; a search of every docs page for the other old forms found the rest already qualified. The
writing-standards check against the pinned blog-craft passes.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-11-28T22:45:54+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: test_config_homes_past_the_gate could pass on the open side (phase 4)

3d890ce4c: config-homes.sh fails when FR_OLD_PATHS=refuse is set and ENDED is not 1; seen failing on a
candidate wrapper that unset the variable.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-11-28T22:45:54+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: s1-followups.sh pinned the R12 refusal only by grepping `touch` and `.fr/` (phase 4)

3d890ce4c: the R12 check greps the `cli_step_refusal` text ("cannot be pointed at the reviewed tip of
the configuration branch"). Scenario tests with -m "": 4 passed.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · the shape file and the FR_SEGMENT docstring left `{` out of the terminators the regex accepts

the shape file and the FR_SEGMENT docstring left `{` out of the terminators the regex accepts

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · docs/ops.md said stage 1 pins the older fr-profiles.yaml only before fr 9.2; ops/gate.py:56,700 pins it at every version

docs/ops.md said stage 1 pins the older fr-profiles.yaml only before fr 9.2; ops/gate.py:56,700 pins it at every version

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · workflow-shapes.md's stamp claimed the R12 cli-step refusal the page never described

workflow-shapes.md's stamp claimed the R12 cli-step refusal the page never described

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · verification-strategies.md left out R11's refusal of a non-whole-path `.fr/` argv element

verification-strategies.md left out R11's refusal of a non-whole-path `.fr/` argv element

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · acceptance row s1-old-settings-copy-retired called `fr settings sync` hidden; it stays listed (R5)

acceptance row s1-old-settings-copy-retired called `fr settings sync` hidden; it stays listed (R5)

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · the shape file counted 5 docs pages; the change edits seven, regenerates cli.md and stamps five

the shape file counted 5 docs pages; the change edits seven, regenerates cli.md and stamps five

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · `fr workflow check <name>` exited 1, not 2, on the R6 per-kind variable refusal

`fr workflow check <name>` exited 1, not 2, on the R6 per-kind variable refusal

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · `fr lenses check` reported the FR_SHIPPED_LENSES_DIR refusal as a .fr/lenses.yaml problem and exited 1

`fr lenses check` reported the FR_SHIPPED_LENSES_DIR refusal as a .fr/lenses.yaml problem and exited 1

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · the R12 refusal named the step but not the matched `.fr` segment

the R12 refusal named the step but not the matched `.fr` segment

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · CI never ran the Python suite past the gate (`--fr-ended`)

CI never ran the Python suite past the gate (`--fr-ended`)

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · test_under_repo_the_argv_is_unchanged never observed the argv

test_under_repo_the_argv_is_unchanged never observed the argv

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · s1-followups.sh ran the source-tree hook library with FR_OLD_PATHS=refuse, so no delivered copy read its own version source

s1-followups.sh ran the source-tree hook library with FR_OLD_PATHS=refuse, so no delivered copy read its own version source

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-11-28T23:30:06+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · the shape file's tests block left out the new transition test modules and the bun preload/transition tests

the shape file's tests block left out the new transition test modules and the bun preload/transition tests

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-11-28T23:30:06+00:00 -->
### lens-review-1 · review · lens review: security, docs-accuracy, errors, tests; 13 in-scope findings, all fixed

Reviewers: security a845cbb8f2a3ed838 (no security defect; one doc contradiction), docs-accuracy ac60a0b57880ce999 (5), errors acebd36ffc31ce97c (3; confirmed the --all traceback is fixed), tests af6093892d3675e4f (4). All feature-dev:code-reviewer on claude-opus-5-5, whole diff since e978355719e3.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: the shape file and the FR_SEGMENT docstring left `{` out of the terminators the regex accepts

45be696cf (docstring), bd88a8130 (shape).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: docs/ops.md said stage 1 pins the older fr-profiles.yaml only before fr 9.2; ops/gate.py:56,700 pins it at every version

e678632f5: qualifier removed, stamp corrected.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: workflow-shapes.md's stamp claimed the R12 cli-step refusal the page never described

e678632f5: the page says a `cli` step whose `run:` holds a `.fr/` path is refused with exit 2 under quiet and stealth.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: verification-strategies.md left out R11's refusal of a non-whole-path `.fr/` argv element

e678632f5: every configuration-space argv file runs from the tip; `--cfg=.fr/x` refuses the walk; name the file as a whole argument.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: acceptance row s1-old-settings-copy-retired called `fr settings sync` hidden; it stays listed (R5)

9097bd28d: `fr acceptance amend --op reword`.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: the shape file counted 5 docs pages; the change edits seven, regenerates cli.md and stamps five

bd88a8130: the shape names the seven pages, cli.md and the stamp-only five.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: `fr workflow check <name>` exited 1, not 2, on the R6 per-kind variable refusal

5c7afbb4d: shipped dirs resolved up front, exit 2; red first: test_shipped_defaults_resolve.py::test_past_the_gate_a_per_kind_variable_is_refused_through_its_kinds_error[workflow check fr-goal].

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: `fr lenses check` reported the FR_SHIPPED_LENSES_DIR refusal as a .fr/lenses.yaml problem and exited 1

5c7afbb4d: the refusal reaches the command, exit 2; red first: the [lenses check] case of the same test.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: the R12 refusal named the step but not the matched `.fr` segment

45be696cf: `segment_excerpt` quotes the segment as written; red first: test_config_argv_guard.py::test_a_cli_step_naming_a_config_path_is_refused_under_quiet (4 cases).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: CI never ran the Python suite past the gate (`--fr-ended`)

93768c2a1, a9a893b0f: daily scheduled .github/workflows/s1-ended.yml (`pytest -m "" --fr-ended`, contents: read), excluded from the CI budget; test_s1_ended_workflow.py red first; spec-journal discovery s1-ended-workflow-goes-with-the-transition ties it to the R17 removal.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: test_under_repo_the_argv_is_unchanged never observed the argv

45be696cf: the scenario logs its arguments and the test asserts `--cfg=.fr/x` and the checkout path arrive unchanged; seen failing with the under-repo guard broken.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: s1-followups.sh ran the source-tree hook library with FR_OLD_PATHS=refuse, so no delivered copy read its own version source

247ad82c0: the scenario runs the library `fr hermes install` delivers with FR_OLD_PATHS unset: VERSION 9.1.0 reads the old allowlist, 9.2.0, unreadable and missing VERSION do not.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-11-28T23:30:06+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: the shape file's tests block left out the new transition test modules and the bun preload/transition tests

bd88a8130: listed.
