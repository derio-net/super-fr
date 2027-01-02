<!-- fr:journal-schema=8 -->
# Journal: 2027-01-omp-plugin-recovery--omp-upgrade

<!-- fr:journal kind=discovery scope=plan id=reload-keep-measured created=2027-01-02T15:56:48+00:00 phase=1 -->
### reload-keep-measured · discovery · /reload keep and /reload run the newly installed extension code from the unchanged path, in the same session (phase 1)

Re-measured by this executor on omp 19.9.2: a throwaway HOME, interactive sessions in a private
tmux server, the scripted model tests/scenarios/_omp_upgrade_walk.py, and a local marketplace
whose one plugin (version `current` in the catalog and plugin.json) held only a scratch capture
extension in hooks/pre/ that logs every module load, factory run, session_start,
session_shutdown and before_agent_start with a per-copy tag. Each copy was swapped in whole,
then `omp plugin marketplace update` and `omp plugin upgrade super-fr@derio-net--super-fr`;
the directory stayed `derio-net--super-fr___super-fr___current`.
1. The code running afterwards is the new one. After the upgrade, the turn before the reload
   still reached the old tag's before_agent_start; after `/reload keep` only the new tag's.
2. The old code gets the main session's `session_shutdown` with
   `{"type": "session_shutdown", "reason": "reload"}`; closing the terminal (tmux
   kill-session) sends `reason: "shutdown"`. Same shape, agent and fields as the committed
   captures tests/fixtures/omp/events/session_shutdown-main-reload.json and
   session_shutdown-main-shutdown.json, which are kept.
3. `session_start` follows at once, `{"type": "session_start"}` with no reason, under the same
   session id.
4. Both run again: the new module is evaluated first (before the old shutdown), then the new
   factory.
A second session started on that release, upgraded again and given plain `/reload`, did the
same (reason "reload", new module then factory, session_start). A session started on a
versioned directory (1.0.0), which the move then deleted (marketplace remove, add the `current`
copy, plugin upgrade), ran the new module from `___current` after `/reload keep`.
The live scenario confirms it with fr's real extension: after `/reload keep` the notice is gone
and the turn gets the new release's rule text (RULEMARK-THREE, none of the older one).

<!-- fr:journal kind=decision scope=plan id=reload-command created=2027-01-02T15:56:48+00:00 phase=1 -->
### reload-command · decision · The reload command is /reload keep: in the notice, the installer's message and docs/omp.md (phase 1)

The spec's Risks section made the word depend on the measurement (discovery reload-keep-measured):
`/reload keep` loads the new extension code from the unchanged path and keeps the session and its
id, so the notice, the installer's recovery message and docs/omp.md name it, and none asks for a
restart. The extension names it once, `RELOAD_COMMAND` in packages/fr-omp-extension/src/index.ts.

<!-- fr:journal kind=decision scope=plan id=not-armed-status-stays created=2027-01-02T15:56:48+00:00 phase=1 -->
### not-armed-status-stays · decision · The not-armed warning stays on the status line for the rest of the session, with the notice after it (phase 1)

P1.T4.S3 gives `setStatus` one caller (`showStatus`), which composes fr's segment or the
not-armed warning, then the stale-guard notice. The warning stands in for the segment once set,
so a later segment refresh after a binding `bash` call no longer overwrites it, as it did before;
the session stays refused for good (p3-r3), so the warning now says so for as long. Pinned by
shell.test.ts "the warning stays over a later segment refresh, and the stale-guard notice
follows it", which fails against origin/main's index.ts.

<!-- fr:journal kind=discovery scope=plan id=marketplace-list-shape created=2027-01-02T15:56:48+00:00 phase=1 -->
### marketplace-list-shape · discovery · `omp plugin marketplace list` prints each marketplace as `  <name>  <source>`, which is how install.sh tells the move (phase 1)

omp 19.9.2: `Configured Marketplaces:`, a blank line, then one line per marketplace, its name and
the directory it was added from. install.sh reads the source there to tell the one-time move
(registered at another directory) from a later install (registered at ~/.cache/fr/omp/marketplace).
The live scenario's move asserts the installer's "Moving omp's derio-net--super-fr" line against
the real omp; the stub omp of tests/integration/test_install_omp.py prints the same shape.

<!-- fr:journal kind=discovery scope=plan id=scenario-fails-on-main created=2027-01-02T15:56:48+00:00 phase=1 -->
### scenario-fails-on-main · discovery · The live scenario's part (a) fails on origin/main's install.sh with Unknown agent, and the whole scenario passes on this branch (phase 1)

P1.T6.S3, re-run by this executor. A copy of this checkout with scripts/install.sh from
origin/main, and the scenario cut to part (a): the install gave
`derio-net--super-fr___super-fr___11.23.0`, the upgrade to the next release replaced it with
`___11.23.1`, and the open session's next dispatch returned `Task Walk0 failed preflight:
Unknown agent "fr-spec-reviewer" ... Searched: ... derio-net--super-fr___super-fr___11.23.0/agents`;
no child ran. On this branch the whole tests/scenarios/omp-upgrade-live.sh passed
(`ok: omp-upgrade-live`), parts (a) to (e) and the uninstall, with the real fr.
The new bun tests of P1.T2-T4 fail against origin/main's index.ts and release.ts (14 failures
and release.test.ts's missing `releaseIn`), and pass on this branch.

<!-- fr:journal kind=discovery scope=plan id=real-fr-binding created=2027-01-02T15:56:48+00:00 phase=1 -->
### real-fr-binding · discovery · Part (c) of the live scenario now binds through the real fr: attach and detach, fr's state and its session index (phase 1)

tests/scenarios/omp-upgrade-live.sh makes its workspace with the real `fr isolation up
--branch feat` (host-worktree mode, after `fr init validator-wrapper`) in a throwaway repository
under the throwaway HOME, and puts a wrapper first on PATH that logs each `fr isolation
attach|detach` the extension asks for and then execs the caller's fr (in `fr verification walk`
and test_scenarios.py the candidate's install; here this checkout's .venv fr). Checked in fr's
state (`fr isolation status --repo <base> --format json`) and the index
~/.cache/fr/sessions/<id>.json: the session is bound once it starts; after `/reload keep` and
after `/reload` it is bound by the same binding (unchanged `first_attached_at`, so no detach
and re-attach in between) and no detach was asked for; once the session ends it is gone from
both. A stand-in `gh` that exits 1 stands for "no forge" (see finding status-needs-gh).

<!-- fr:journal kind=discovery scope=plan id=row-coverage created=2027-01-02T15:56:48+00:00 phase=1 -->
### row-coverage · discovery · What covers each of the five rows: one live scenario part, and CI tests for the parts that need no omp (phase 1)

Scenario for every row: tests/scenarios/omp-upgrade-live.sh (test_scenarios.py
test_omp_upgrade_live; exits 3, a skip, without omp, python3, tmux, jq, rsync, git or fr).
- omp-upgrade-keeps-agents (R1, R2, R4): part (a). CI: packages/fr-omp-extension/test/release.test.ts
  (hooks/VERSION first); tests/integration/test_install_omp.py
  test_a_fresh_install_builds_the_copy_and_registers_it, test_claude_codes_marketplace_and_manifest_are_unchanged,
  test_an_installed_plugin_is_upgraded_not_installed_again, test_a_second_install_leaves_no_file_the_new_source_lacks,
  test_the_marketplace_copy_of_the_omp_bundle_is_the_committed_one.
- omp-fixed-path-move (R3, R8, R9): part (d) and the uninstall. CI: test_install_omp.py
  test_a_versioned_install_moves_to_the_copy_and_says_how_sessions_recover, test_the_recovery_message_appears_on_the_move_only,
  test_a_move_omp_refused_prints_no_recovery_steps, test_the_install_after_a_half_done_move_prints_the_recovery_steps,
  test_a_failed_omp_step_warns_by_name_and_never_fails_the_install, test_a_copy_that_cannot_be_built_warns_and_registers_nothing,
  test_uninstall_reverses_exactly_the_omp_install. R9: `fr docs check` and the docs-accuracy lens.
- omp-reload-keeps-workspace (R5): part (c), with the real fr. CI: session.test.ts
  "session_shutdown: unbind the main session only" (a reload of the main session detaches nothing;
  shutdown, quit and a non-string reason detach; a subagent never).
- omp-subagents-keep-rules (R6): part (e). CI: session.test.ts "the rules are shared by every session of the process".
- omp-stale-guard-notice (R7): part (b), with the visual captures. CI: session.test.ts
  "the stale-guard notice"; shell.test.ts "the warning stays over a later segment refresh, and the
  stale-guard notice follows it".

<!-- fr:journal kind=discovery scope=plan id=swap-window-unmeasured created=2027-01-02T15:56:48+00:00 phase=1 -->
### swap-window-unmeasured · discovery · A dispatch that lands while omp replaces the ___current directory was not measured (phase 1)

The spec's accepted risk. The scenario upgrades between turns; no dispatch ran during the copy.
docs/omp.md says to repeat such a dispatch, which is safe because omp refuses it in preflight.

<!-- fr:journal kind=finding scope=plan id=stand-in-fr-binding created=2027-01-02T15:56:48+00:00 phase=1 state=fixed review_scope=in -->
### stand-in-fr-binding · finding [fixed] (reviewer: in scope) · The live scenario proved the reload binding with a stand-in fr, not the real fr isolation attach/detach (phase 1)

The first attempt's part (c) put a stand-in `fr` on PATH that kept one file per bound session.
Fixed in 39cce1b1f2: part (c) now runs the real fr (discovery real-fr-binding), and parity.yaml's
omp notes for fr-session-bind, fr-session-unbind and status-line now say it was observed live
with the real fr.

<!-- fr:journal kind=finding scope=plan id=recovery-message-on-refused-move created=2027-01-02T15:56:48+00:00 phase=1 state=fixed review_scope=in -->
### recovery-message-on-refused-move · finding [fixed] (reviewer: in scope) · install.sh printed the recovery steps even when omp refused the move, and none after a half-done one (phase 1)

The message was keyed to the source omp listed before the install, so a move omp refused (the
old directory still in place) printed "omp has removed" it; and after a move whose remove
succeeded but whose add failed, the next install saw no marketplace, took itself for a fresh
install, upgraded the versioned directory away and printed nothing. Fixed in f0df797897 and
5dd79260b8: the steps print when the marketplace was registered elsewhere, or at none while the
plugin is installed, and is registered at the copy afterwards. Tests
test_a_move_omp_refused_prints_no_recovery_steps and
test_the_install_after_a_half_done_move_prints_the_recovery_steps (both seen red first);
docs/omp.md says so.

<!-- fr:journal kind=finding scope=plan id=docs-mcp-claim created=2027-01-02T15:56:48+00:00 phase=1 state=fixed review_scope=in -->
### docs-mcp-claim · finding [fixed] (reviewer: in scope) · docs/omp.md said neither /reload nor /reload keep reconnects MCP servers (phase 1)

omp's own docs say that only of ACP and RPC modes (omp://marketplace.md); in the interactive
terminal `/reload` reloads MCP servers (omp://system-prompt-customization.md), and nothing here
measured it. The sentence was removed in 90afc22f3a.

<!-- fr:journal kind=finding scope=plan id=concurrent-unbind-loses-one created=2027-01-02T15:56:48+00:00 phase=1 state=open review_scope=out -->
### concurrent-unbind-loses-one · finding [open] (reviewer: out of scope) · Two fr isolation detach (or attach) at once can leave a session listed in the workspace's state (phase 1)

packages/fr/src/fr/isolation/sessions.py `_drop_binding` and `attach` load the workspace's state
file, change it and save it with no lock. Two omp sessions that end together each start a
detached `fr isolation detach`; both read [S1, S2] and the last write keeps the other one. Seen
in the live scenario (d1 and d2 killed at once: d1 stayed in `fr isolation status` with its index
gone) and reproduced with the real fr in a throwaway repo: attach S1 and S2, then two concurrent
detaches left ['S1'], ['S1'], ['S2'] in three rounds. This change does not touch sessions.py;
the scenario now ends one session at a time. It weakens R5's "ending the session still removes
it" when sessions end together.

<!-- fr:journal kind=finding scope=plan id=status-needs-gh created=2027-01-02T15:56:48+00:00 phase=1 state=open review_scope=out -->
### status-needs-gh · finding [open] (reviewer: out of scope) · fr isolation status crashes with a traceback when gh is not on PATH (phase 1)

With no `gh` on PATH, `fr isolation status --repo <repo> --format json` raised
`FileNotFoundError: [Errno 2] No such file or directory: 'gh'` from its pull-request lookup
instead of reporting no pull request; with a gh that exits 1 it answers `pr: null`. Seen in the
live scenario's narrowed PATH; the scenario now carries a failing gh stand-in. Predates this change.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2027-01-02T15:56:48+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a measurement in a throwaway HOME: its capture extension and driver are scratch files outside the repo, never committed, so there is no product code to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t7 created=2027-01-02T15:56:48+00:00 phase=1 -->
### no-refactor-p1-t7 · discovery · no-refactor-because P1.T7 (phase 1)

a page, parity notes and terminal captures: this task wrote no code

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2027-01-02T16:59:42+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · install.sh tied the recovery message to the marketplace registration, not to the plugin directory being replaced (phase 1)

A failed upgrade printed the steps falsely, and the install that really removed the versioned directory printed nothing. docs/omp.md was wrong there too.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2027-01-02T16:59:42+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · PID-named staging directories survived an interrupted install, later installs and --uninstall (phase 1)

A failed second mv was also not rolled back, though the warning said omp was left as it was.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2027-01-02T16:59:42+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · The registered source was compared as raw text (phase 1)

A HOME with a trailing slash repeated the move on every install and never printed the recovery steps.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2027-01-02T16:59:42+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · docs/omp.md and an install.sh comment said the dispatch fails once (phase 1)

A plain repeat fails again until the session recovers.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2027-01-02T16:59:42+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · test_a_copy_that_cannot_be_built relied on chmod 0555 with no root skip (phase 1)

It would fail when the suite runs as root.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2027-01-02T16:59:42+00:00 phase=1 -->
### review-p1 · review · independent code review of phase 1: 5 findings, all in scope (phase 1)

Reviewer ReviewOmpUpgradeP1 read the whole diff, ran the live scenario on real omp 19.9.2, the bun and installer tests and its own installer probes, and took its own screenshots (from its own run of tests/scenarios/omp-upgrade-live.sh at e1941744d5, started through a shell variable, which fr cannot trace). It raised p1-r1 to p1-r5. Checker FixCheckP1R1 confirmed all five fixed at a1c46c8ff9 and raised nothing new. The reviewer confirmed that concurrent-unbind-loses-one and status-needs-gh predate this change. It also measured the directory swap: ___current was absent for about 0.2 ms.

<!-- fr:journal kind=decision scope=plan id=leave-isolation-bugs-out created=2027-01-02T16:59:42+00:00 phase=1 decided_by=operator -->
### leave-isolation-bugs-out · decision · The two older isolation bugs stay out of this change and get an issue each (phase 1)

Asked what should happen to concurrent-unbind-loses-one and status-needs-gh. The operator chose to leave both out of this change, and allowed one issue in derio-net/super-fr for each problem left out, the install page (s9) included.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2027-01-02T16:59:42+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: install.sh tied the recovery message to the marketplace registration, not to the plugin directory being replaced (phase 1)

Decided from the plugin versions omp lists before and after the install (a1c46c8ff9); tests for the failed upgrade and for no plugin installed, both seen red first.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2027-01-02T16:59:42+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: PID-named staging directories survived an interrupted install, later installs and --uninstall (phase 1)

Fixed names under the install lock, cleared by the next install and by uninstall, and the old copy is put back when the swap fails (a1c46c8ff9); three tests, seen red first.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2027-01-02T16:59:42+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: The registered source was compared as raw text (phase 1)

Compared as one directory with -ef (a1c46c8ff9); a test runs with a trailing slash on HOME, seen red first.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2027-01-02T16:59:42+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: docs/omp.md and an install.sh comment said the dispatch fails once (phase 1)

The page, the comment, the message and the scenario now say dispatches fail until the session recovers (a1c46c8ff9).

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2027-01-02T16:59:42+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: test_a_copy_that_cannot_be_built relied on chmod 0555 with no root skip (phase 1)

The test puts a file where the directory belongs, which stops root too (a1c46c8ff9).

<!-- fr:journal kind=finding scope=plan id=concurrent-unbind-loses-one-resolved created=2027-01-02T16:59:42+00:00 phase=1 state=open resolves=concurrent-unbind-loses-one out_of_scope=true answered_by=operator -->
### concurrent-unbind-loses-one-resolved · finding [out-of-scope] · resolves concurrent-unbind-loses-one: Two fr isolation detach (or attach) at once can leave a session listed in the workspace's state (phase 1)

fr/isolation/sessions.py saves with no lock; this change does not touch it. The reviewer confirmed it predates the change, and the operator left it out.

<!-- fr:journal kind=finding scope=plan id=status-needs-gh-resolved created=2027-01-02T16:59:42+00:00 phase=1 state=open resolves=status-needs-gh out_of_scope=true answered_by=operator -->
### status-needs-gh-resolved · finding [out-of-scope] · resolves status-needs-gh: fr isolation status crashes with a traceback when gh is not on PATH (phase 1)

The pull-request lookup of fr isolation status; this change does not touch it. The reviewer confirmed it predates the change, and the operator left it out.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · /reload keep after the move drops the workspace binding, and the page said it restores everything

The old release's extension handles that reload and detaches on it. Reproduced by the reviewer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · A failed move could still delete the versioned directory, with no steps printed

After a failed marketplace remove the upgrade ran from the old source.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · The page's two claims about /reload keep, new rules and a kept prompt cache, could not both hold

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · docs/reference/install.md promised the recovery steps in cases where they are not printed

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2027-01-02T17:51:07+00:00 state=open review_scope=out -->
### l-docs-accuracy-r5 · finding [open] (reviewer: out of scope) · docs/omp.md and an install.sh comment say omp exits 0 on a refused marketplace add or plugin install; omp 19.9.2 exits 1

The check that lists again afterwards is still harmless.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2027-01-02T17:51:07+00:00 state=open review_scope=out -->
### l-docs-accuracy-r6 · finding [open] (reviewer: out of scope) · docs/reference/install.md leaves out the OpenCode agents that install.sh installs

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · The page said omp holds back tool list changes after /reload keep; omp 19.9.2 applies them at once on some models

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · The page said /reload keep keeps the cache when no rule changed; the acceptance reminder changes the prompt too

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · omp-upgrade-live.sh kept the caller's HERMES_HOME, so its installs and uninstall could change a real Hermes home

HERMES_HOME was not set on the host that ran it, and that Hermes home was not changed.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · install.sh printed omp's registered marketplace source, with a token a Git URL may hold

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · The notice asked for a reload beside the not-armed warning, and that reload lifts the refusal

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2027-01-02T17:51:07+00:00 state=open review_scope=out -->
### l-security-r4 · finding [open] (reviewer: out of scope) · The older omp-install.sh scenario keeps the caller's HERMES_HOME too

Its install and uninstall could change a real Hermes home.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · The stub omp hid that a refused move still upgraded from the old source

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · No CI test used the extension's own release, hooks/VERSION and rules paths

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · Uninstall was not tested for a user who no longer has omp

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2027-01-02T17:51:07+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · No CI test checked the installer's rebinding step

<!-- fr:journal kind=review scope=plan id=review-lenses created=2027-01-02T17:51:07+00:00 -->
### review-lenses · review · lens review of the whole diff: docs-accuracy, security and tests

Three fresh reviewers raised 10 findings in scope and 3 out of scope. Three fix-check rounds, each with a fresh checker, raised 3 more in scope (l-tests-r4, l-docs-accuracy-r7, l-docs-accuracy-r8) and confirmed every in-scope finding fixed at 11115358b8.

<!-- fr:journal kind=decision scope=plan id=move-reload-rebind created=2027-01-02T17:51:07+00:00 -->
### move-reload-rebind · decision · R3 as delivered: on the one-time move /reload keep does not restore the workspace binding, so the message names the command that does

The spec says /reload keep restores everything. The extension that handles that one reload is the old release's, which this change cannot alter, and it drops the binding. The installer's message and the page say so and name `fr isolation up --branch <its branch>`. Every later reload keeps the binding (R5).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: /reload keep after the move drops the workspace binding, and the page said it restores everything

The installer's message and docs/omp.md now say so and name `fr isolation up --branch`, which binds the session again. The live scenario proves it with the v11.24.0 extension (95b4588661).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: A failed move could still delete the versioned directory, with no steps printed

The installer upgrades only when omp has the marketplace at the copy (95b4588661).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: The page's two claims about /reload keep, new rules and a kept prompt cache, could not both hold

The page no longer claims anything about omp's prompt cache (c72841db6c, 11115358b8).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: docs/reference/install.md promised the recovery steps in cases where they are not printed

The sentence now ties them to replacing the versioned plugin (95b4588661).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2027-01-02T17:51:07+00:00 state=open resolves=l-docs-accuracy-r5 out_of_scope=true -->
### l-docs-accuracy-r5-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r5: docs/omp.md and an install.sh comment say omp exits 0 on a refused marketplace add or plugin install; omp 19.9.2 exits 1

The claim predates this change, which only rewrapped it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2027-01-02T17:51:07+00:00 state=open resolves=l-docs-accuracy-r6 out_of_scope=true -->
### l-docs-accuracy-r6-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r6: docs/reference/install.md leaves out the OpenCode agents that install.sh installs

This change did not touch that section.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: The page said omp holds back tool list changes after /reload keep; omp 19.9.2 applies them at once on some models

Sentence removed (11115358b8).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: The page said /reload keep keeps the cache when no rule changed; the acceptance reminder changes the prompt too

Sentence removed (11115358b8).

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: omp-upgrade-live.sh kept the caller's HERMES_HOME, so its installs and uninstall could change a real Hermes home

The scenario keeps a short list of variables and drops all others (95b4588661).

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: install.sh printed omp's registered marketplace source, with a token a Git URL may hold

The source is not printed; a test registers a URL with a login (95b4588661).

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: The notice asked for a reload beside the not-armed warning, and that reload lifts the refusal

The not-armed warning stands alone; the page says to restart omp instead (95b4588661).

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2027-01-02T17:51:07+00:00 state=open resolves=l-security-r4 out_of_scope=true -->
### l-security-r4-resolved · finding [out-of-scope] · resolves l-security-r4: The older omp-install.sh scenario keeps the caller's HERMES_HOME too

This change does not touch that file.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: The stub omp hid that a refused move still upgraded from the old source

The stub refuses a name it has and installs the registered source's version; the test asserts that no upgrade ran (95b4588661).

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: No CI test used the extension's own release, hooks/VERSION and rules paths

bundle.test.ts loads the committed bundle from a plugin directory with nothing injected (95b4588661).

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: Uninstall was not tested for a user who no longer has omp

A test installs, removes omp and uninstalls (95b4588661).

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2027-01-02T17:51:07+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: No CI test checked the installer's rebinding step

The step is one of the parts the recovery tests require, in order (c72841db6c).

<!-- fr:journal kind=finding scope=plan id=concurrent-unbind-loses-one-resolved-2 created=2027-01-02T18:02:48+00:00 phase=1 state=open resolves=concurrent-unbind-loses-one tracked_by=https://github.com/derio-net/super-fr/issues/2430 -->
### concurrent-unbind-loses-one-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2430] · resolves concurrent-unbind-loses-one: Two fr isolation detach (or attach) at once can leave a session listed in the workspace's state (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2430.

<!-- fr:journal kind=finding scope=plan id=status-needs-gh-resolved-2 created=2027-01-02T18:03:03+00:00 phase=1 state=open resolves=status-needs-gh tracked_by=https://github.com/derio-net/super-fr/issues/2431 -->
### status-needs-gh-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2431] · resolves status-needs-gh: fr isolation status crashes with a traceback when gh is not on PATH (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2431.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved-2 created=2027-01-02T18:03:21+00:00 state=open resolves=l-docs-accuracy-r5 tracked_by=https://github.com/derio-net/super-fr/issues/2432 -->
### l-docs-accuracy-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2432] · resolves l-docs-accuracy-r5: docs/omp.md and an install.sh comment say omp exits 0 on a refused marketplace add or plugin install; omp 19.9.2 exits 1

Filed at deliver as https://github.com/derio-net/super-fr/issues/2432.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved-2 created=2027-01-02T18:03:40+00:00 state=open resolves=l-docs-accuracy-r6 tracked_by=https://github.com/derio-net/super-fr/issues/2434 -->
### l-docs-accuracy-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2434] · resolves l-docs-accuracy-r6: docs/reference/install.md leaves out the OpenCode agents that install.sh installs

Filed at deliver as https://github.com/derio-net/super-fr/issues/2434.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved-2 created=2027-01-02T18:04:05+00:00 state=open resolves=l-security-r4 tracked_by=https://github.com/derio-net/super-fr/issues/2435 -->
### l-security-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2435] · resolves l-security-r4: The older omp-install.sh scenario keeps the caller's HERMES_HOME too

Filed at deliver as https://github.com/derio-net/super-fr/issues/2435.
