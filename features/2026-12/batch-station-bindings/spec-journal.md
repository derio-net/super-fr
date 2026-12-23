<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-station-bindings

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-23T05:35:24+00:00 input=true -->
### brief · discovery · Operator brief: derio-net/super-fr#2185

S4-A: stations, host bindings and fr hosts check

Part of #1656, which records the operator decisions. Needs nothing else.

**Outcome.** A repo states which stations it has and which access each needs. A host states who staffs them. `fr hosts check` names every binding or fallback that cannot work, before anything starts.

- Repo: `.fr/stations.yaml` with `requires:`, `profile:` and `limit:` per station, and shipped defaults for the five roles in use. It selects access, so it is guarded configuration: on an unprotected configuration branch fr uses the shipped file.
- Host: `~/.config/fr/hosts.yaml`, outside every repo, with bindings (runner, harness, model), what each provides, the profiles this host can enter, fallbacks, slots and served spaces.
- The check refuses an unknown station, a missing capability, a runner without `SessionMessenger`, a profile the host cannot enter, and a dead model. A model that cannot be probed says `unprobed`, never ok.
- A profile's `reach:` is declared and checked for form here. The live probe belongs to the Router.

Build the reader on the fix for #2010. Read profiles through the existing reader; no edits in `fr/isolation`, `fr/triage` or the queue.

Batch note: operator decisions are recorded on #1656; do not ask them again. pytest -n 2 at most, one run at a time; CI is the suite evidence. Keep docs stamps minimal. Leave the PR draft; never approve or merge.

<!-- fr:journal kind=decision scope=spec id=q-station-merge created=2026-12-23T05:35:24+00:00 decided_by=operator -->
### q-station-merge · decision · A repo's entry replaces the shipped station of the same name; the others stay

Round 1, question 1. Per station, not whole file. Spec R2.

<!-- fr:journal kind=decision scope=spec id=q-reach-form created=2026-12-23T05:35:24+00:00 decided_by=operator -->
### q-reach-form · decision · reach: is a list of host:port, no wildcards

Round 1, question 2. Each entry must name something one bounded connect can test. Spec R8.

<!-- fr:journal kind=decision scope=spec id=q-base-2010 created=2026-12-23T05:35:24+00:00 decided_by=operator -->
### q-base-2010 · decision · Write now, merge main once PR #2196 has landed, before deliver

Round 1, question 3. This PR does not carry #2196's commits. If #2196 has not landed by then, stop at a draft and say so. Spec Design, guarded read.

<!-- fr:journal kind=decision scope=spec id=q-verification created=2026-12-23T05:35:24+00:00 decided_by=operator -->
### q-verification · decision · Strategy candidate, gate developer

Round 1, question 4. Every behaviour is observable in fixture repos with the installed candidate; nothing is held after merge. Spec Verification.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The spec has no `## Test Plan` section, and test_plan is on

check: consistency
target: spec
evidence: spec headings (Requirements, Design, Design shape, Verification, Implementation Plans); /tmp/sb-settings.json artifacts.test_plan=on; journal q-verification ("nothing is held after merge")
scope: this spec leaves out a section that the repo's settings require.
`artifacts.test_plan` is `on`, so fr expects a `## Test Plan` heading, and this spec has none. Peer specs settle the same "nothing after merge" case with one line (batch-restart-fresh-sessions/spec.md:221-223: "None: every requirement is proven by CI tests before merge; no row needs a released build."). Add `## Test Plan` with that statement, which matches q-verification.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The two Verification rows leave R1, R2, R5, R8, R10 and R11 unproven and cite no requirement ids

check: consistency
target: spec
evidence: spec ## Verification (rows hosts-check-names-impossible-bindings, stations-guarded-configuration); R1, R2, R5, R8, R10, R11
scope: requirements that the design promises have no acceptance evidence.
The rows cover R6/R7/R9 (hosts-check.sh) and R3 (stations-guarded.sh) only. Nothing proves R1's closed-world errors naming file and field, R2's per-station merge (decision q-station-merge), R5's provides-or-runner fallback, R8's `fr validate artifacts` report on a malformed `reach:` (decision q-reach-form), R10's class-only read outside the runner's environment, or R11's page and generated command table. Peer specs tag each row with its R ids (batch-restart-fresh-sessions/spec.md:212-217). Add rows, or extend the two existing ones, so every requirement is named, and cite the R ids.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The runners' HARNESSES tables use `claude`, not the fr id `claude-code`, so "derive" needs a stated mapping

check: codebase
target: spec
evidence: packages/fr-herdr/src/fr_herdr/runner.py:113-117 (keys claude, opencode, omp); packages/fr-claude-cloud/src/fr_claude_cloud/runner.py:30 (HARNESSES = {"claude"}), :81 (payload default "claude"); packages/fr/src/fr/harness/model.py:23 (claude-code, opencode, hermes, omp, codex, copilot-cli); spec Design "Runner facts", R4, R6
scope: the design states an equivalence that does not hold in the code it would derive from.
R4 makes a binding's `harness:` an id of `fr.harness.HARNESSES`, and the Design says the herdr runners "derive" their new `harnesses` attribute from their own `HARNESSES` table. That table is keyed by herdr/payload kinds (`claude`), so a plain derivation would never contain `claude-code`, and every Claude Code binding on herdr would be refused under R6. The cloud runner already has a module-level `HARNESSES = {"claude"}` beside the new class attribute that would say `claude-code`. Name the translation (payload kind → fr harness id), where it lives, and that the class attribute holds fr ids only.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The spec's "declared profile" and default-profile rule disagree with how fr resolves profiles, and a repo with no profiles fails every binding

check: codebase
target: spec
evidence: packages/fr/src/fr/isolation/types.py:594-596 (discover_profiles = .devcontainer/*/devcontainer.json), :664-678 (resolve_profile: `default` only if a profile dir exists, else the only dir); spec R2 ("default: of the profile declarations, else the only declared one"), R6
scope: the rule as written diverges from the existing resolver the spec says it reuses; unsure whether this is intended.
fr picks the default profile from the `.devcontainer/<profile>/` directories, not from `profiles.yaml` entries, and accepts `default:` only when that directory exists. R2/R6's "declared" can be read either way, so `fr hosts check` and `fr isolation up` could pick different profiles. Under R6 as written, a repo with no profiles at all (host-worktree mode, `FR_ISOLATION_TARGET=worktree`) gets every profile-less station refused for "default profile cannot be told". Define "declared" as the set resolve_profile uses, and say what a repo with no profiles gets.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · One host file serves several spaces, so "a station the repo does not have" fails the check in every other repo

check: consistency
target: spec
evidence: spec R4 (`spaces:` lists several spaces; one host file), R6 (refuses "a station the repo does not have"), R9 (unstaffed is information "because another host may staff it"), R3 (unprotected branch → shipped stations only); brief ("The check refuses an unknown station")
scope: the design gives a wrong answer for a host that serves more than one repo; tagged in, though the brief asks for the refusal, because the brief does not settle the multi-space case.
`hosts.yaml` lives on the host and names many spaces. A binding for `tester`, which repo A declares, is therefore refused when `fr hosts check` runs in repo B, and the check exits 1 there. The same happens in repo A itself whenever its configuration branch is unprotected, because R3 then drops A's own stations. R9 treats the reverse situation (an unstaffed station) as information for exactly this reason. Say how "unknown" is judged: against every station the host's served spaces declare, or only when this space is served, or as information when the station is a repo station ignored under R3.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Nothing says how bindings treat the shipped `engine` station, which no agent staffs

check: consistency
target: spec
evidence: packages/fr/src/fr/workflow/model.py:58-61 (the engine cannot be a coordinator), :218-230 (engine steps are CLI/group, never an executing agent); spec R2 (five shipped stations incl. engine), R9 (stations nobody staffs are listed)
scope: as written, the output is always noisy and accepts a meaningless binding; unsure whether #1656 settles it.
`engine` steps are run by fr itself (`kind: cli`/group). Under R9, every host would list `engine` as unstaffed forever, and R4/R6 would accept a runner/harness/model binding for it. Say that `engine` takes no binding: a binding for it is refused, and it is never reported as unstaffed. Or say why the spec treats it like any other station.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The shipped stations' `requires:` and `limit:` values are never stated

check: consistency
target: spec
evidence: spec R2 ("fr ships the five stations its workflows use"), Design ("plugins/super-fr/defaults/stations/stations.yaml"), R6 (capability refusal); packages/fr/src/fr/capabilities.py:35-37
scope: the spec leaves out content that decides what the check refuses.
With no repo file (or on an unprotected branch), the shipped `requires:` decide which bindings R6 refuses. The spec says only that the shipped stations name no profile. State each shipped station's `requires:` (from the closed set git/tests/scm/browser/network/devcontainer) and `limit:`, or that they are empty, so the plan builds and tests a fixed file.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Under R3, a quiet repo with no configuration branch yet refuses, where the profile read answers "nothing declared"

check: codebase
target: spec
evidence: packages/fr/src/fr/config/degraded.py:152 (_origin_lacks_branch), :167 (read_profiles returns {} when the branch is known absent); spec R3 ("When fr cannot tell (the tip cannot be fetched …) it refuses"), Design "The guarded read"
scope: the new reader gives a different answer from the existing profile reader in the same command.
`read_profiles` separates a branch known to be absent (`ls-remote` exit 2, or no stealth clone yet) from a failed fetch, and treats the first as "the space declares nothing". `usable_text`, as specified, has no such case. On a quiet repo before `fr-config` exists, `fr hosts check` would read profiles as empty and then refuse on stations.yaml (exit 2). Add the known-absent branch to `usable_text` (shipped stations, no refusal) and to the stations-guarded scenario.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The Design shape leaves out files the change has to edit

check: consistency
target: spec
evidence: tests/unit/test_migration_trigger.py:198-213 (the `.claude/rules/artifact-versioning.md` "Exempt commands" paragraph must name every READ_ONLY_COMMANDS member); tests/unit/test_import_direction.py:39 (_SOFT_POINTS, which the Design text extends); tests/unit/test_tripwire_shipped_defaults.py:33,50 (KINDS, and the assertion that the defaults tree holds exactly those kinds); docs/reference/cli.md:94-322 (generated:cli-tree, R11); spec ## Design shape
scope: the picture shows less than the Design text and R11 describe.
Adding `hosts` to READ_ONLY_COMMANDS fails the rule-prose test unless artifact-versioning.md names it. A fourth defaults kind fails the tripwire's exact-kinds assertion. The Design text names the `_SOFT_POINTS` change, and R11 names the generated command table. None of these four files is in the shape. Add them, so the drawing matches the Design.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The spec does not say which package owns `RunnerFacts`, and fr.stations cannot import fr_dispatch

check: codebase
target: spec
evidence: tests/unit/test_import_direction.py:39-55 (only commands/<soft point> may import fr_dispatch); spec Design "Declarations" (check.py over "a `runner name -> RunnerFacts | reason` lookup") and "Runner facts" (`fr_dispatch.registry.runner_facts`)
scope: under the boundary test, the design is ambiguous enough to break the build.
`fr.stations.check` is pure and lives in `fr`, so it cannot name a type defined in `fr_dispatch`. Say that `RunnerFacts` is defined in `fr` (e.g. `fr.stations.model`) and that `runner_facts` returns it, since fr_dispatch may import fr. Alternatively, say that hosts_cmd translates the result.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Beside gates_problem, reach_problem never runs on a version-1 profiles file

check: codebase
target: spec
evidence: packages/fr/src/fr/artifacts/structure.py:945 (validate_profiles: a v1 file returns through ProfilesV1 before the gates_problem loop); packages/fr/src/fr/services/legacy.py:31 (ProfilesV1.profiles: dict[str, Any]); spec R8, Design "reach.py"
scope: R8's promise has a hole that the new key opens; low impact.
`validate_profiles` checks profile entries only on the version-2 path. A v1 file returns early, and its per-profile keys are untyped, so a malformed `reach:` there would pass `fr validate artifacts`, against R8. Either check `reach:` on both paths or say that R8 holds for version 2 only.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The exit code for a malformed `reach:` is ambiguous, and hosts check cannot see one on an unprotected branch

check: consistency
target: spec
evidence: spec R8 ("fr hosts check … report a malformed one"), R9 (exit 1 = a refused binding, 2 = a file malformed); packages/fr/src/fr/config/degraded.py:37-40 (PROFILE_KEPT_ENTRY = ("purpose",))
scope: two requirements give different answers for one input.
A malformed `reach:` is neither a refused binding nor obviously a malformed file under R9, so its exit code is unspecified. On an unprotected branch `profiles_config` drops `reach:`, so R8's hosts-check report cannot happen there. State the exit code, and that the check sees `reach:` only when profiles are read whole.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-23T05:45:15+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · The spec does not say how the host bindings' `model:` relates to `fr models` tier bindings

check: codebase
target: spec
evidence: packages/fr/src/fr/models.py:1-15 (harness → tier → model bindings, repo over user, ~/.config/fr/models.yaml at :62-64); spec R4 (binding `model:`), R7 ("the existing binding probe")
scope: the change introduces a second source for which model staffs work; unsure whether #1656 already decides this.
`~/.config/fr/models.yaml` already binds harness/tier to a model, and its probe is the one R7 reuses. `hosts.yaml` adds a per-station `model:` beside it. Say whether the two are independent, or which one wins once the Router dispatches, so later parts (S4-C/D) do not inherit two answers.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-23T05:45:15+00:00 -->
### spec-review · review · independent spec review: 13 findings

verified:
- packages/fr/src/fr/capabilities.py:35 — CAPABILITIES closed set
- packages/fr/src/fr/yamlio.py:24 — StrictLoader refuses repeated keys
- packages/fr/src/fr/workflow/model.py:33 — Station pattern ^[a-z][a-z0-9-]{0,62}$
- packages/fr/src/fr/bindings/ids.py:25 — valid_model_name, exported at bindings/__init__.py:11
- packages/fr/src/fr/bindings/__init__.py:23 — default_prober_for returns None for harnesses with no probe (unprobed)
- packages/fr/src/fr/bindings/probe.py:272,312 — ProbeCache.probe(..., fresh=False)
- packages/fr/src/fr/ops/profile.py:36 — gates_problem(entry) -> str | None
- packages/fr/src/fr/artifacts/structure.py:945 — validate_profiles calls gates_problem
- packages/fr/src/fr/services/legacy.py:25 — ProfilesV1 tolerates unknown per-profile keys
- packages/fr/src/fr/models.py:51 — xdg_config_home
- packages/fr/src/fr/_shipped.py:91-99,111 — LEGACY_ENV_VARS drives KINDS and _kind
- scripts/sync-defaults-data.py:24 — KINDS tuple to extend
- plugins/super-fr/defaults/ — workflows, lenses, verifications only (stations/ is new)
- plugins/super-fr/defaults/workflows/fr-goal.yaml:69-268 — stations product-owner, architect, developer, reviewer, engine
- plugins/super-fr/defaults/verifications/candidate.yaml — strategy candidate exists
- packages/fr/src/fr/config/degraded.py:66 — usable_bytes (checkout presence test the Design avoids)
- packages/fr/src/fr/config/degraded.py:167 — read_profiles drops all but purpose on an unprotected branch
- packages/fr/src/fr/config/space.py:59 — SPACE_FILES (no stations key yet)
- packages/fr/src/fr/isolation/types.py:609 — profiles_config(repo_root, *, unknown_ok)
- packages/fr-dispatch/src/fr_dispatch/registry.py:39 — runner_units precedent: load the class, never build it
- packages/fr-dispatch/src/fr_dispatch/protocols.py:197-205 — SessionMessenger runtime_checkable protocol
- packages/fr-herdr/src/fr_herdr/runner.py:270, hc_runner.py:539 — both herdr runners implement message
- packages/fr-claude-cloud/src/fr_claude_cloud/runner.py:122 — cloud runner implements message
- packages/fr-cncd — no message method (refused with no rule of its own)
- packages/fr/src/fr/artifacts/trigger.py:100 — READ_ONLY_COMMANDS (no hosts yet)
- tests/unit/test_import_direction.py:39 — _SOFT_POINTS has three entries (hosts_cmd.py would be the fourth)
- packages/fr/src/fr — no existing `hosts` command or hosts.yaml reader
- ConfigSpace.text — deliberately absent here (PR #2196), per the brief and decision q-base-2010

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The spec has no `## Test Plan` section, and test_plan is on

Added `## Test Plan` with the reason nothing is post-merge.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The two Verification rows leave R1, R2, R5, R8, R10 and R11 unproven and cite no requirement ids

Verification lists all four rows with their R ids and says what holds R11.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The runners' HARNESSES tables use `claude`, not the fr id `claude-code`, so "derive" needs a stated mapping

Design, runner facts: the attribute holds fr ids and `fr_herdr.runner` translates `claude` once.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The spec's "declared profile" and default-profile rule disagree with how fr resolves profiles, and a repo with no profiles fails every binding

New R2a: the repo's profiles are what `fr isolation up` can enter, with its default rule; no profiles means none is needed.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: One host file serves several spaces, so "a station the repo does not have" fails the check in every other repo

R4 and R6: a binding may name the spaces it is for, and the check skips it elsewhere.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Nothing says how bindings treat the shipped `engine` station, which no agent staffs

R6 and R9: `engine` takes no binding and is never reported as unstaffed.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The shipped stations' `requires:` and `limit:` values are never stated

R2 states each shipped station's requires and that none has a limit or a profile.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Under R3, a quiet repo with no configuration branch yet refuses, where the profile read answers "nothing declared"

R3 and Design: a branch known to be absent means the shipped stations.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The Design shape leaves out files the change has to edit

The shape names the rule file, both pinned tests and the generated tables.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The spec does not say which package owns `RunnerFacts`, and fr.stations cannot import fr_dispatch

`RunnerFacts` is `fr.stations.model`'s and fr_dispatch returns it.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Beside gates_problem, reach_problem never runs on a version-1 profiles file

R8 and Design: `reach:` is checked on both versions of the file.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The exit code for a malformed `reach:` is ambiguous, and hosts check cannot see one on an unprotected branch

R6 and R8: a malformed `reach:` refuses the station's bindings, exit 1; the unprotected case is stated.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-23T05:45:15+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: The spec does not say how the host bindings' `model:` relates to `fr models` tier bindings

R4: `model:` is the station session's own model; `fr models` picks its children's.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-23T05:45:35+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  hosts-check-names-impossible-bindings: developer
  profile-reach-form: developer
  stations-guarded-configuration: developer
  stations-repo-declares-access: developer
row_kinds:
  hosts-check-names-impossible-bindings: candidate
  profile-reach-form: candidate
  stations-guarded-configuration: candidate
  stations-repo-declares-access: candidate
run_gate: developer
run_kind: candidate
```
