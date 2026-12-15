<!-- rendered by fr for run 2026-12-15-feat-omp-harness; edit above this line only -->

## Requirements

<details>
<summary>Requirements</summary>

| ID | Requirement |
|---|---|
| R1 | `fr.harness.model.HARNESSES` and `fr.harness.prose.SUPPORTED_HARNESSES` gain `omp`; every `parity.yaml` surface carries an `omp` cell; `TOOL_VOCABULARY["omp"]` is `{"before_subagent_spawn", "session_stop"}` and `ARGUMENT_VOCABULARY["omp"]` is `{"isolated"}`; the prose harness labels gain omp. |
| R2 | Every `omp` cell is at least as strong as the `opencode` cell of the same surface (`enforced` > `partial` > `advisory` > `absent` > `unsupported`), or carries a `scope_note` naming the omp capability that is missing. No `omp` cell is `unsupported`. `fr-phase-executor-guard`, `fr-run-idle-guard`, `fr-isolation-required`, `fr-isolation-guard` and `fr-merged-pr-push-guard` are `enforced` on omp; a measurement that puts one of these five below `enforced` stops the run and goes to the operator as a spec defect. |
| R3 | `fr harness parity --check` observes `omp` from `// super-fr-parity:` markers in `packages/fr-omp-extension/src` and fails on a declared `omp` cell no marker backs. |
| R4 | The harness-neutral logic of `packages/fr-opencode-plugin` moves into `packages/fr-harness-core`: pure decisions that take plain values and return verdicts, plus the helpers they need (`tools`, the session-directory types). The OpenCode plugin keeps only adapters over OpenCode's events and behaves as before: its bun tests assert what they asserted before, and the delivered plugin directory loads in a real OpenCode 2.x. |
| R5 | `packages/fr-omp-extension` is the omp adapter over the core. A build script bundles it into one self-contained module, `plugins/super-fr/hooks/pre/fr-omp.js`, committed, with a header recording the digest of its sources, of `bun.lock` and the bun version. bun is pinned in one file that the build script and CI both read; the script refuses another version. A Python tripwire fails on a stale digest, CI's bun job rebuilds the bundle and fails on any byte difference, and Claude Code's hooks are unchanged by the file. |
| R6 | On omp the extension blocks, with fr's reason, a call of any tool whose input names a file path to write when the edit gate denies that path: `write`, every `edit` wire mode (`sloppy`, `hashline`, `apply_patch`, `replace`, `patch`) and every other omp tool phase 1 finds that writes a path. A write-tool input whose target paths cannot all be read is blocked (fail closed). |
| R7 | On omp the extension applies the shell gate and the merged-PR push guard to `bash` `command`, and the shell gate to `user_bash`, to the command the model or user wrote. A code-running tool whose input names no path (`eval`, `user_python`) is judged by the shell gate's rule and, since its code cannot be read for writes, blocked in an fr-enabled base clone while the pipeline sentinel is armed (fail closed). |
| R8 | On omp every model-issued `bash` command runs with the binary pin (`FR_HARNESS_FR`, POSIX single-quoted) and `FR_HARNESS=omp` in its environment, by a fixed prefix the extension adds to `input.command`; every fr reader of an omp command (the gates, R14's readers) sees the command without that prefix. |
| R9 | On omp the extension arms the pipeline sentinel when a pipeline skill is invoked (a `read` of `skill://<name>`, or a slash-command prompt that `before_agent_start` carries), binds on `session_start` and unbinds on the main session's `session_shutdown`, shows the acceptance nag once per session, and shows fr's status through `ctx.ui.setStatus`. |
| R10 | On omp the idle guard answers `session_stop` of the main session with `{decision: "block", reason}` naming the next command whenever `fr run check --idle` says the run is idle, at most once per run position, as the Claude Code Stop hook does. |
| R11 | The five shipped rules reach every omp session, the main session and each task subagent, and each rule's text appears once in what the model is sent, whatever else on the host (`~/.claude/rules`, the plugin's `rules/`) also delivers it. |
| R12 | On omp, fr-goal dispatches a phase executor and the spec reviewer through the `task` tool, using the agents `plugins/super-fr/agents/` provides. The extension's `before_subagent_spawn` sets the subagent's model to `Attempt.bound` of the run's one open attempt whose `agent_type`, its tier suffix removed, is the spawned agent's name; with no such attempt, or more than one, it sets nothing. A `task` call that asks for an isolated workspace for `fr-phase-executor` or `fr-spec-reviewer` is blocked, naming super-fr#420. With no `task` tool, fr-goal runs the phase inline as it does today. |
| R13 | `fr.harness.detect` recognises an omp session from `FR_HARNESS=omp`, and fr reads the session id from `PI_SESSION_ID`. |
| R14 | The run's session and the gates that read a session store (`operator-gate`, `out-of-scope-operator-guard`, `spec-review-independence`, `visual-evidence`, `deliver-tests-provenance`, `dispatch-holder-identity`) read omp's session JSONL: the top-level session of the calling process, never a subagent's. A store fr cannot read records the evidence as unverified with a warning, as on OpenCode, never as passed. |
| R15 | `fr.usage` has an omp reader over the session JSONL that returns the harness's own tokens and dollars per session, side calls included, and returns `unavailable`, never zeros, when it cannot read them. `fr usage` classifies omp's tool names. |
| R16 | `fr models` accepts omp bindings in omp's `provider/id` form and refuses another form by name. `fr models check` probes an omp binding with one real omp call: `live` when it answers, `dead` only on a provider error that names the model as unavailable, `unknown` otherwise; a listing in `omp models` alone is never `live`. |
| R17 | `fr_herdr` runs omp: the harness table gains `omp` (herdr kind `omp`, `--model`); a batch whose `launch.harness` is `omp` dispatches into a herdr tab that starts `omp --session-id <uuid> --model <model>` with a uuid fr chose and records in the managed descriptor, takes up the brief, and status, focus, message, close and adopt work for it as for Claude. |
| R18 | An idle omp herdr session is restarted, replaced on a new model (`fr triage batch replace`) and recovered after its pane is lost (`fr triage batch replace --recover`), each by reopening the recorded session id with `--restore`, so the run's turn and its subagents carry on; a session with no recorded id is refused by name. Because fr cannot see a draft in an omp input box (no screen capture; the first C-c clears it), the driver's automatic idle restart skips omp panes, and an operator-run omp restart or replacement refuses unless an explicit flag acknowledges that a draft would be discarded. A recovery that carries a recovery HOLD sends the HOLD brief to the restored session through the normal submission checkpoints, so the HOLD overrides carrying on, as it does for Claude and OpenCode. |
| R19 | `scripts/install.sh`, when `omp` is on `PATH`, registers the installed marketplace with omp and installs or upgrades `super-fr` from it, and when `herdr` is on `PATH` too runs `herdr integration install omp`; `--uninstall` removes only those; with no `omp`, nothing omp-related runs. |
| R20 | Every `**Harness — <topic>:**` clause in skill, agent and rule prose also says what omp does; the neutrality scan holds with omp in `SUPPORTED_HARNESSES`; the edited agents re-render through the `agents` artifact kind, and the OpenCode and Hermes mirrors are regenerated. |
| R21 | The README harness table, an operator page for omp (`docs/omp.md`) and both copies of the fr-isolation rule describe omp, and `fr docs check` passes. |
| R22 | An artifact a released fr would refuse because it records the harness `omp` (a run cursor's `Attempt.harness`, and any other kind that validates a harness against `HARNESSES`) moves its kind's `current_version` with a stamp-only migration, so an older fr reports "written by a newer fr; upgrade" instead of a validation error. |

</details>
[the spec at the pushed commit](https://github.com/derio-net/super-fr/blob/31a2eabfdea113100e92ef237e381b3872419abd/features/feat__omp-harness/docs/fr/specs/2026-12-15-omp-harness-design.md)

## Test Plan

<details>
<summary>Test Plan</summary>

1. Unit: `HARNESSES`, `SUPPORTED_HARNESSES` and the vocabularies carry omp with the entries R1
   names; `parity.yaml` parses; no `omp` cell is `unsupported`; each is at least the `opencode`
   cell or carries a scope note; R2's five are `enforced`.
2. Unit: the omp observer reads the extension's markers; `fr harness parity --check` fails when
   one is removed.
3. Bun: the core's tests; the OpenCode plugin's tests unchanged in what they assert, green over
   the core.
4. Integration: `test_opencode_plugin_delivery.py` (delivered files equal a fresh build) and
   `test_opencode_plugin_live.py` (OpenCode 2.x loads the delivered server and TUI bundles).
5. Bun: the omp extension over a fake host, per surface: each path-writing tool's fixture
   blocked outside isolation and allowed inside; an unrecognised write input blocked; `bash`
   and `user_bash` gated; push guard; the pin prefix quoted, with an identity containing a
   space and one containing `'`; the sentinel armed from the captured skill-load fixture;
   bind on `session_start`, unbind on `session_shutdown`; status set; `session_stop` blocked
   once per position and never for a subagent; the nag once; each rule once; `task` with
   `isolated` blocked for the two agents; `before_subagent_spawn` returns `Attempt.bound` and
   nothing with zero or two open attempts; a hung `fr` (handler error and timeout) yields the
   surface's own verdict, never omp's block, except where that verdict is a block.
6. Tripwire: the bundle's digest matches its sources, `bun.lock` and `.bun-version`; CI's bun
   job rebuilds it byte-equal; the build script refuses another bun; `hooks.json` and the hook
   pairing are unchanged by the file.
7. Unit: `fr run dispatch-model` over cursors with zero, one and two open attempts, tiered and
   plain `agent_type`.
8. Unit: `fr.harness.detect` returns `omp` for `FR_HARNESS=omp`; telemetry reads the session id
   from `PI_SESSION_ID`.
9. Unit: the omp store readers over captured JSONL (root walk from a subagent, an operator
   answer, a log-writing command with the pin prefix, a dispatch holder); an unreadable store is
   unverified.
10. Unit: the omp usage reader sums a captured session and returns `unavailable` on a missing
    one; `fr usage` classifies omp's tool names.
11. Unit: `fr models` accepts `provider/id` for omp and refuses another form; `OmpProber`
    reports `live`, `dead` and `unknown` from captured probe outputs, and a model listed by
    `omp models` but erroring is not `live`.
12. Unit: `fr_herdr` over the stubbed `_run_herdr` seam: omp dispatch argv with `--session-id`
    and `--model`, the uuid in the descriptor, adopt/list kinds; restart, replacement and
    recovery argv with `--restore`; refusal with no recorded uuid. `fr triage batch replace` and
    `--recover` on an omp batch.
13. Migration: a run cursor with an `omp` attempt carries the new stamp; the chain reaches it hop
    by hop; an older stamp migrates; the agents kind re-renders.
14. Scenario (`candidate`): install.sh into a throwaway `HOME` with `omp` on `PATH` registers the
    marketplace and installs `super-fr`; omp discovers the skills, rules, agents and the
    extension; `--uninstall` removes exactly those; with no `omp`, nothing runs.
15. Prose: the neutrality scan passes with omp in `SUPPORTED_HARNESSES`; the mirror tripwires are
    green.
16. client-live walks: `omp-live-gates`, `omp-live-subagents`, `herdr-omp-live`.

</details>
[the spec at the pushed commit](https://github.com/derio-net/super-fr/blob/31a2eabfdea113100e92ef237e381b3872419abd/features/feat__omp-harness/docs/fr/specs/2026-12-15-omp-harness-design.md)

## Plan

- Phase 1: Skeleton: omp measured and captured, omp in fr's harness vocabulary, detection and the R22 stamps (R1 HARNESSES part, R2 declaration, R3, R13, R22) (complete)
- Phase 2: One TypeScript core for every gate, and one pinned build (R4, R5 build part) (complete)
- Phase 3: The omp extension: gates, session surfaces, subagent guard, bundled into the plugin (R2 cells, R5–R12 extension side) (complete)
- Phase 4: fr reads omp: session store evidence, usage, model bindings and dispatch-model (R12 verb, R14–R16) (complete)
- Phase 5: herdr runs omp batches with the full lifecycle (R17, R18) (complete)
- Phase 6: install.sh delivers omp, the prose names omp, the docs describe it (R19–R21, R1 SUPPORTED_HARNESSES) (complete)
[the plan at the pushed commit](https://github.com/derio-net/super-fr/blob/31a2eabfdea113100e92ef237e381b3872419abd/features/feat__omp-harness/docs/fr/plans/2026-12-15-omp-harness/_meta.yaml)

## Findings

- `s1` (spec) — The 'harness-neutral' modules R4 moves depend on session.ts/tools.ts that stay in the OpenCode plugin, and several are OpenCode handler factories — **fixed**
- `s2` (spec) — OpenCode delivery layout, imports, the TUI and marker.ts's VERSION lookup are unspecified once code moves to fr-harness-core — **fixed**
- `s3` (spec) — Python tests and tripwires pin fr-opencode-plugin/src paths; the move breaks them or drops coverage — **fixed**
- `s4` (spec) — The pin prefix leaves the space-containing fr identity unquoted, and readers would see the rewritten command — **fixed**
- `s5` (spec) — The byte-equal bundle check depends on an unpinned bun version in CI — **fixed**
- `s6` (spec) — The Design shape leaves out modules that branch on harness (usage, visual, operator, long_commands, launch, pyproject exclude, run_cmd budget) — **fixed**
- `s7` (spec) — R18 is blocked: fr triage batch replace and --recover hardcode claude/opencode — **fixed**
- `s8` (spec) — The Test Plan leaves R9 bind/sentinel/status, R13, R15 classify, R16 health, R5 Claude-unchanged and the R4 live load untested — **fixed**
- `s9` (spec) — R20's prose edits need the agents kind stamp, its migration, both mirror syncs and SUPPORTED_HARNESSES — **fixed**
- `s10` (spec) — An Attempt.harness of omp is unreadable by a released fr; the run kind stamp is not addressed — **fixed**
- `s11` (spec) — R11 exactly-once ignores install.sh's ~/.claude/rules copy, and the RULES.md fallback is unmeasured — **fixed**
- `s12` (spec) — Arming the sentinel on omp (the skill invocation shape) is unmeasured, though the shell gate and push guard depend on it — **fixed**
- `s13` (spec) — omp blocks the tool on a handler error or timeout; the spec sets no time limit and no per-surface fail-open/closed rule — **fixed**
- `s14` (spec) — R6 gates only write/edit, while OpenCode's enforced cell gates every file-writing tool — **fixed**
- `s15` (spec) — R12 names a DispatchRecord that no longer exists; it should be Attempt.bound plus an agent_type matching rule — **fixed**
- `s16` (spec) — R16 takes the omp models catalogue as liveness, against the bindings rule — **fixed**
- `s17` (spec) — R2 fixes five surfaces at enforced while §A says cells land at measured strength, with no tie-break — **fixed**
- `s18` (spec) — omp's task tool collides with OpenCode's 'task tool' vocabulary entry; the spelling is a decision, not a measurement — **fixed**
- `s19` (spec) — The herdr session uuid's record is unnamed (managed.Descriptor.session, Literals are opencode/claude only) — **fixed**
- `omp-f1` (plan, phase 3) — eval cells write files with no path in the tool_call input, outside both the write gate and the shell gate — **fixed**
- `p1-r1` (plan, phase 1) — observe test skips omp registration-file existence check with no removal tied to phase 3, weakening an existing guard — **fixed**
- `p1-r2` (plan, phase 1) — test_harness_omp asserts every real omp cell is absent, which breaks as soon as phase 3 raises a cell — **fixed**
- `omp-h20` (plan, phase 2) — Consumer install now needs exactly the pinned bun to deliver the OpenCode plugin — **fixed**
- `p2-r1` (plan, phase 2) — consumer install.sh needed exactly the pinned bun to deliver the OpenCode plugin and exited 1 otherwise — **fixed**
- `p2-r2` (plan, phase 2) — guard.ts stripped the pin prefix only after the anchored cd detection, so a pinned cd <worktree> && … lost every cd allowance — **fixed**
- `p2-r3` (plan, phase 2) — core sentinel.ts took OpenCode's execute.after skill-call shape and printed 'OpenCode session'; not harness-neutral per R4 — **fixed**
- `p2-r4` (plan, phase 2) — install.md covered only fr-opencode-plugin/src while the gates moved to fr-harness-core; build and delivery scripts uncovered; 'one module' wording wrong — **fixed**
- `sec-1` (plan, phase 3) — paths.ts skipped a loosely written second section header, so a gated path could ride along with an allowed one — **fixed**
- `sec-2` (plan, phase 3) — normalizeTarget resolved a leading ~/ under the cwd, judging the wrong file — **fixed**
- `sec-3` (plan, phase 3) — An unreadable omp session id read as 'no pipeline', so the shell and code gates failed open — **fixed**
- `sec-4` (plan, phase 3) — A known writer's unusable path-named value was dropped, and the call judged on its usable siblings — **fixed**
- `p3-r1` (plan, phase 3) — an unreadable known-writer input was allowed when the session cwd was not fr-enabled, discarding strictly-read base-clone paths; R6 says blocked — **fixed**
- `p3-r2` (plan, phase 3) — nested ast_edit relative paths were judged against ctx.cwd, not the parent bash's cwd/cd, and directory/glob roots were judged as single files — **fixed**
- `p3-r3` (plan, phase 3) — sec-3 siblings: PI_SESSION_ID env fallback named another session, arming was silently dropped with no session id, and cwdOf substituted process.cwd() — **fixed**
- `p3-r4` (plan, phase 3) — the 20 s tool_call budget did not cover synchronous git calls; resolveMarker ran per path, contrary to spec §D — **fixed**
- `p3-r5` (plan, phase 3) — the bundle tripwire digest omitted tsconfig.json, so a bundle-changing edit passed the Python tripwire — **fixed**
- `sec-5` (plan, phase 3) — a glob could climb with .. hidden inside braces or classes (automated security review) — **fixed**
- `sec-6` (plan, phase 3) — a directory/glob scope could contain a nested fr-enabled clone without a valid marker (automated security review) — **fixed**
- `sec-7` (plan, phase 3) — parent cwd tracking missed directory changes other than bare cd/pushd/popd (automated security review) — **fixed**
- `sec-8` (plan, phase 3) — parent cwd denylist missed $VAR, quoting and escapes (automated security review) — **fixed**
- `sec-9` (plan, phase 3) — glob validator missed bracket ranges, escapes and leading-dot segments (automated security review) — **fixed**
- `sec-10` (plan, phase 3) — option-word checks could not catch bundled/abbreviated options or wrapper programs (automated security review) — **fixed**
- `sec-11` (plan, phase 3) — omp tool option words and leading-glob words could relocate or expand into options (automated security review) — **fixed**
- `sec-12` (plan, phase 4) — omp_store defaulted a bash result with no integer status to exit 0 (or 1), inferring evidence — **fixed**
- `sec-13` (plan, phase 4) — PI_SESSION_FILE and parentSession were trusted whenever they named an existing file — **fixed**
- `sec-14` (plan, phase 4) — The session id went into glob patterns with only / and * stripped — **fixed**
- `p4-r1` (plan, phase 4) — job_result status defaulted to completed with a denylist, so failed/cancelled children counted as finished with partial text as reviewer evidence — **fixed**
- `p4-r2` (plan, phase 4) — child_file/OmpSession.child accepted <stem>/<AgentId>.jsonl without checking the child's header or parentSession — **fixed**
- `p4-r3` (plan, phase 4) — omp usage reader labelled a partly priced session cost exact and skipped unpriced calls and undiscovered nested subagents silently — **fixed**
- `p4-r4` (plan, phase 4) — session header lookups and root walks parsed whole JSONL files (up to 5000 in the fallback scan) to read the first line — **fixed**
- `p4-r5` (plan, phase 4) — classify_omp dead phrases were broad, so a non-retirement error could read as dead and block a good binding for 6 h — **fixed**
- `p4-r6` (plan, phase 4) — operator-gate parity notes omitted that git-ask and leftovers always refuse on omp, that any user message counts as an answer, and that other user-attributed sources are unknown — **fixed**
- `omp-f2` (plan, phase 5) — An omp restart cannot see a draft in omp's input box, and C-c C-c discards it — **refuted**
- `p5-r1` (plan, phase 5) — omp restart (automatic via the driver's restart_idle) and replacement sent C-c C-c with no draft check, so an operator's draft was lost — **fixed**
- `p5-r2` (plan, phase 5) — omp recovery sent no HOLD brief and wait_ready required idle, so a pane lost mid-turn read as failed or resumed without the HOLD — **fixed**
- `p5-r3` (plan, phase 5) — omp dispatch never saved the submission-started checkpoint before _submit, unlike OpenCode — **fixed**
- `p5-r4` (plan, phase 5) — adopt of an omp session did not check herdr's omp integration, so its status could read idle forever — **fixed**
- `p6-r1` (plan, phase 6) — version_surfaces() hard-required the new fr-harness-core and fr-omp-extension package.json at the merge-base, so check-change-fragment.py exited before its added-surface rule — **fixed**
- `p6-r2` (plan, phase 6) — a stray product-tree .changes/feat-omp-harness.yaml under the quiet placement, inert for the gate and release and never consumed — **fixed**
- `p6-r3` (plan, phase 6) — install.sh ran a bare omp plugin upgrade, which could upgrade every installed omp plugin — **fixed**
- `p6-r4` (plan, phase 6) — install.sh warned only on non-zero exit while omp exits 0 on a refused add or install, and matched by substring — **fixed**
- `l-tests-r1` (plan) — herdr omp restart/replacement had no test for an omp that never exits, a failing restore, or a restore landing in a shell — **fixed**
- `l-tests-r2` (plan) — omp-extension.sh and omp-install.sh skip in CI, so the installed bundle was never checked there — **fixed**
- `l-tests-r3` (plan) — the Python bundle tripwire checked the header digest only, so a body edit with an intact header passed — **fixed**
- `l-tests-r4` (plan) — the hooks.json unchanged check skipped when origin/main was unreadable — **fixed**
- `l-security-r1` (plan) — the omp bash gate judged a model-supplied input.cwd that omp's bash tool does not take — **fixed**
- `l-security-r2` (plan) — find_session_file accepted PI_SESSION_FILE outside the sessions directory — **fixed**
- `l-security-r4` (plan) — OmpFile.dispatches mapped children to tasks by position, so a partial spawn could mislabel the agent type — **fixed**
- `l-security-r5` (plan) — core decideShell allowed on an internal error while the omp gates claim fail-closed — **fixed**
- `l-security-r6` (plan) — whether omp's bash keeps cd across calls was never settled, and the gate assumes ctx.cwd — **fixed**
- `l-security-r7` (plan) — before_subagent_spawn ran fr run dispatch-model, which can migrate and commit mid-run — **fixed**

## Out-of-scope findings

- `s20` (spec) — OpenCode's TOOL_VOCABULARY still names the 1.x 'task tool'; 2.x uses subagent — **deferred** → https://github.com/derio-net/super-fr/issues/2037
- `p4-r7` (plan, phase 4) — test_set_names_the_file_it_changed fails under -n on a long temp path (rich path wrap); the branch only changed a help string and message wording — **deferred** → https://github.com/derio-net/super-fr/issues/2038
- `l-tests-r5` (plan) — the bun fake host runs handlers sequentially with no timeout or error isolation, so omp's real dispatch semantics rest on the live walks — **deferred** → https://github.com/derio-net/super-fr/issues/2039
- `l-security-r3` (plan) — transcript evidence readers trust model-controlled env and model-writable stores (as on OpenCode), so observed evidence defends against a sloppy agent, not a hostile one — **deferred** → https://github.com/derio-net/super-fr/issues/2040
- `omp-ci-acceptance-fold` (plan) — CI's acceptance check under quiet does not fold the PR's own feature root, so an in-flight amendment re-pointing moved test refs stays red until merge — **deferred** → derio-net/super-fr#2042

## Shape of the change

# Shape of the change — omp harness (as delivered)

```
packages/
├── fr-harness-core/          + NEW  shared TS core extracted from fr-opencode-plugin
│   └── src/  guard edit marker sentinel bind idle nag pin push rules segment spawn tools …
├── fr-opencode-plugin/       ~ now imports the core; dist/index.js + dist/tui/* committed
│                               (sha256 header, tripwire + CI byte-diff; delivery copies, never runs bun)
├── fr-omp-extension/         + NEW  omp extension (bun-bundled)
│   └── src/  index.ts (hooks: tool_call gate, before_agent_start rules,
│             before_subagent_spawn, session bind/unbind, idle, status)
│             scope.ts (nested-tool placement allowlist, 20 s / 20k-entry budget)
│             spawn-model.ts (model from `fr run dispatch-model`)
├── fr/src/fr/
│   ├── harness/   ~ omp in HARNESSES, SUPPORTED_HARNESSES, parity.yaml column, observer
│   ├── run/       + omp_store.py (session JSONL, children, job statuses)
│   │              + dispatch_model.py (`fr run dispatch-model`)  ~ observed.py OmpSession
│   ├── usage/     + readers/omp.py (exact only when every call priced)
│   ├── bindings/  ~ probe.py OmpProber, classify_omp (dead only on 404/not_found)
│   └── artifacts/ + run_omp_harness.py (run 12→13)  ~ agents kind 10→11
└── fr-herdr/src/fr_herdr/
    + omp.py   integration gate (`current` only), --session-id/--restore, HOLD brief
    ~ runner/restart/replacement/recovery/managed: omp lifecycle;
      driver restart skips omp; --omp-discard-drafts / --discard-omp-draft
plugins/super-fr/
  + hooks/pre/fr-omp.js        committed bundle of fr-omp-extension (drift tripwire)
  ~ skills/agents/rules        omp sentence in every per-harness clause
scripts/
  + build-ts.sh, ts_bundle_digest.py      ~ install.sh: omp marketplace + plugin,
  ~ version_surfaces.py, check-change-fragment.py (new TS surfaces; base read tolerant)
docs/  + omp.md   ~ herdr-control-sessions.md, install.md, explainers' stamps
tests/ + fixtures/omp, fixtures/herdr/omp (captured live, phase 1); scenarios omp-*.sh, herdr-omp.sh
```

```
omp session ──tool_call──▶ fr-omp.js ──▶ fr-harness-core decision ──▶ allow | block(reason)
            ──task───────▶ before_subagent_spawn ──▶ fr run dispatch-model ──▶ model
fr run resolve ──▶ omp_store (JSONL, children) ──▶ reviewer / executor evidence
fr_herdr ──▶ herdr integration status (omp: current?) ──▶ omp --session-id <uuid> | --restore
```

## Release note

**minor**: ` fr knows omp (oh-my-pi) as a harness and fully supports it: gates, subagents, evidence readers, usage, model bindings and herdr batches `

## Review lenses

| Lens | Why | Files examined | Findings |
| --- | --- | --- | --- |
| docs-accuracy | rule `docs/explainers/*.md, docs/*.md, docs/reference/*.md` (docs/explainers/01-fr-goal.md) | 13 | none |
| security | spec-review phase 1: "The change rewrites model shell commands (quoting) and adds fail-closed path parsing and gate adapters whose errors block or allow tools"; review-phase phase 1: "harness-parity: omp gates must reach enforced, eval included (omp-f1)" | 34 | l-security-r1 fixed, l-security-r2 fixed, l-security-r3 out of scope (https://github.com/derio-net/super-fr/issues/2040), l-security-r4 fixed, l-security-r5 fixed, l-security-r6 fixed, l-security-r7 fixed |
| tests | spec-review: "A byte-equal bundle drift check, fake-host fixtures captured from a live omp, and a large new Test Plan need a whole-feature look" | 14 | l-tests-r1 fixed, l-tests-r2 fixed, l-tests-r3 fixed, l-tests-r4 fixed, l-tests-r5 out of scope (https://github.com/derio-net/super-fr/issues/2039) |

## Pre-merge verification owed

- `herdr-omp-live` — Inside a live herdr, an omp batch is dispatched, restarted, replaced on a new model and recovered after its pane is closed, and its run carries on each time — `fr verification walk --run 2026-12-15-feat-omp-harness --model <model> --strategy client-live --client <client-repo> --row herdr-omp-live`
- `omp-live-subagents` — In a real omp fr-goal run, a phase executor dispatched through the task tool runs on the tier's bound model and follows the shipped rules — `fr verification walk --run 2026-12-15-feat-omp-harness --model <model> --strategy client-live --client <client-repo> --row omp-live-subagents`
- `omp-live-gates` — In a real omp session in an fr-enabled fixture repo, an edit and a shell write outside isolation are blocked with fr's reason, and the session's stop on an idle run is refused with the next command — `fr verification walk --run 2026-12-15-feat-omp-harness --model <model> --strategy client-live --client <client-repo> --row omp-live-gates`
- [ ] Ready: the walk above is run and recorded (`fr acceptance set-status --walk <log> --harness <h> --model <m> --strategy <s> --notes ... --feature 2026-12-15-omp-harness`)

## Post-merge verification owed

None.

## Manual operations

None.

## PR settle

- `git.settle.conflicts`: `fix` (default)
- `git.settle.ci`: `fix` (default)

The repo setting applies.

## Owed actions discharged

Not applicable: under this placement fr's journals live outside the checkout, so `fr journal resolve` closed each discharged owed issue at once.

## Tests

CI (`ci-ok`) green on `fa69dc8e62b8b231ed7634e3253a3f8f67ff7478` merged with `e528ede7aead6a1c32150eea8b87b8210c42df07`.

## Proportionality

```text
proportionality: merge-base e528ede7aead6a1c32150eea8b87b8210c42df07

## Unreferenced new files

- packages/fr-opencode-plugin/test/spawn-resolved.test.ts

## Out-of-plan touches

- .gitignore
- packages/fr-dispatch/src/fr_dispatch/protocols.py
- packages/fr-herdr/README.md
- packages/fr/src/fr/commands/usage_cmd.py
- scripts/check-change-fragment.py
- scripts/ts_bundle_digest.py — justified by p2-r1-resolved, p3-r5
- tests/fixtures/hooks/capture_guard_verdicts.py
- tests/fixtures/hooks/guard-verdicts.yaml
- tests/fixtures/hooks/guard-world.sh
- tests/fixtures/isolation-decision-cases.json
- tests/fixtures/run_verdict/provenance/gate_degradation_notice-bad-harness.json
- tests/fixtures/run_verdict/provenance/gate_degradation_notice-undetected.json
- tests/own_current.py

## Size

25307 lines changed (+21100 -4207; fr artifacts excluded) against an estimate of 11400 (2.2×).
FLAG: above 2× the estimate — add a justification line to the PR body.

## Phases

6 agentic phases serve 22 of 22 requirements (R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R12, R13, R14, R15, R16, R17, R18, R19, R20, R21, R22).
```

## Cost

| step | turns | cost | main turns | main cache-read / output | main cost | subagent turns | subagent cache-read / output | subagent cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| brainstorm | 83 | $0.00 | 37 | 6.4M / 37k | $0.00 | 46 | 7.4M / 18k | $0.00 |
| spec-review | 74 | $0.00 | 10 | 2.5M / 31k | $0.00 | 64 | 11.2M / 48k | $0.00 |
| plan | 14 | $0.00 | 14 | 4.3M / 25k | $0.00 | — | — | — |
| plan-review | — | — | — | — | — | — | — | — |
| implement | 1,275 | $0.00 | 114 | 32.8M / 110k | $0.00 | 1,161 | 241.1M / 874k | $0.00 |
| journal-check | — | — | — | — | — | — | — | — |
| lens-review | 179 | $0.00 | 10 | 2.3M / 16k | $0.00 | 169 | 31.5M / 105k | $0.00 |
| deliver | — | — | — | — | — | — | — | — |
| (outside run) | 141 | $0.00 | 74 | 21.1M / 36k | $0.00 | 67 | 8.0M / 32k | $0.00 |
| **total** | | $0.00 | | | | | | |

| phase | tier | bound | ran | executor turns | executor cache-read / output | executor cost | reviewer turns | reviewer cache-read / output | reviewer cost | orchestrator turns | orchestrator cache-read / output | orchestrator cost |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | standard | claude-sonnet-5 | claude-sonnet-5-5 ≠ | 181 | 42.2M / 118k | $0.00 | 17 | 2.0M / 11k | $0.00 | 27 | 8.5M / 26k | $0.00 |
| 2 | hard | claude-opus-5-5 | claude-opus-5-5 | 178 | 41.1M / 128k | $0.00 | 36 | 5.9M / 20k | $0.00 | 14 | 3.2M / 14k | $0.00 |
| 3 | hard | claude-opus-5-5 | claude-opus-5-5 | 138 | 34.9M / 126k | $0.00 | 33 | 6.0M / 30k | $0.00 | 29 | 7.9M / 26k | $0.00 |
| 4 | standard | claude-sonnet-5 | claude-sonnet-5-5 ≠ | 104 | 25.5M / 85k | $0.00 | 16 | 2.1M / 12k | $0.00 | 15 | 4.7M / 15k | $0.00 |
| 5 | hard | claude-opus-5-5 | claude-opus-5-5 | 96 | 22.3M / 77k | $0.00 | 28 | 4.2M / 20k | $0.00 | 12 | 4.1M / 14k | $0.00 |
| 6 | standard | claude-sonnet-5 | claude-sonnet-5-5 ≠ | 82 | 15.7M / 52k | $0.00 | 20 | 2.7M / 13k | $0.00 | 16 | 4.1M / 15k | $0.00 |

_`ran` is shown only for an attempt that recorded its bound model; `≠` marks a phase that ran on a different model family._

Sessions: 1 read, 0 unavailable.
