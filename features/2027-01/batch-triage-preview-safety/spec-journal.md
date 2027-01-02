<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-triage-preview-safety

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-02T12:45:15+00:00 input=true -->
### brief · discovery · Operator brief, batch triage-preview-safety (super-fr#2417)

batch triage-preview-safety. Batch title: Keep copied triage previews off the live state branch.

super-fr#2417. Triage: rendering from a copied state directory can silently publish to the live state branch.
A copied scope with Git metadata can displace real history. triage_cmd._sync_with_ref accepts the copy as a writer; overview_command stores a snapshot and _push_if_changed publishes it. Observed on the live branch; repaired by 2ea7ad5a9.
Note: Wave 40: protect preview and sync at the shared boundary. Keep intentional custom scopes and driver publication working. Reproduce only against a disposable local remote.

Why these belong together: Urgent wave 40 incident #2417. Protect state sync from copied preview directories, not only one page. No host session scan. Preserve real custom writers, lease, privacy and compare-and-swap behavior. All experiments, walks and renders must use synthetic fixtures isolated from the real home, with disposable local remotes and no access to live scopes. Do not copy real scope data or run live triage commands. Use scoped checks; full suite in CI. Draft at deliver only; do not approve or merge.

Issue body, Expected:
- Previewing a copy must not silently sync with or publish to the live scope, even when the copy includes all metadata and matches the current remote tip. A render should be usable locally without modifying the original state. Give an actionable explanation if an operation needs explicit authorization.
- Protect the shared state-sync boundary, not just one HTML page. Distinguish an intentionally configured writer (including supported custom directories, relocated state and cloud operation) from a copied directory. A copied marker alone cannot prove intent. Do not rely on scanning other sessions or a driver happening to hold the lease.
- Preserve normal sync, retention, privacy checks, lease and compare-and-swap protections. Document a safe way to render disposable previews.
- Prove with a disposable local remote and real CLI that rendering from a full copy with changed inputs leaves the original and remote byte-for-byte unchanged, including the snapshot about to age out. Cover a matching tip, a live driver lease, a moved tip, and a legitimate writer that must still publish. Do not test against a real triage scope, remote or running driver.

<!-- fr:journal kind=decision scope=spec id=q1-authorise created=2027-01-02T12:45:15+00:00 decided_by=operator -->
### q1-authorise · decision · A custom --dir becomes a writer by one remembered command

Question 1. `fr triage state writer --dir X --yes`, once per directory and after moving it. Until then the directory stays local. An existing custom directory needs it once after the upgrade. Rejected: a flag on every command.

<!-- fr:journal kind=decision scope=spec id=q2-acts created=2027-01-02T12:45:15+00:00 decided_by=operator -->
### q2-acts · decision · An unconfirmed copy refuses to act on the forge or runners

Question 2. Reads, renders and local edits work with one notice; drive, dispatch, merge, cancel, lease and queue refuse with exit 2 before acting. Rejected: blocking only the state sync.

<!-- fr:journal kind=decision scope=spec id=q3-publish created=2027-01-02T12:45:15+00:00 decided_by=operator -->
### q3-publish · decision · A copy also skips the publish and alert commands

Question 3. A custom directory that publishes needs the same one-time command, even with no state repo.

<!-- fr:journal kind=decision scope=spec id=q4-verification created=2027-01-02T12:45:15+00:00 decided_by=operator -->
### q4-verification · decision · Verified by the candidate strategy, no post-merge gate

Question 4. The installed build runs a scenario with the real CLI against a local bare remote and synthetic scopes. Nothing to walk after the merge.

<!-- fr:journal kind=finding scope=spec id=s1 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Low-level guards use refusal, not settle, so the default directory is refused on paths that skip _sync_with_ref

target: spec
check: codebase
evidence: spec §Design "The boundary" (push_state/release_lease_ref/fetch_now "call refusal first"), R2, R9; triage_state_cmd.py:402-413 (`state push`, resolve_state_dir sync=False, then push_state); triage_state_cmd.py:314,362 (reconcile-closeout --yes, sync=False/prepare=False, then push_state); triage_drive_cmd.py:500-504 (drive pass fetch_now before the acts resolve at :514)
scope: the guard placement is this change's design; it breaks R2 for existing commands
`refusal` gives a reason for a default directory that holds no `.state-writer`. Only `settle` confirms it, and only `_sync_with_ref`, `_push_if_changed`, acts and publish call `settle`. So after the upgrade, `fr triage state push`, `reconcile-closeout --yes` and a `drive pass` on a non-empty default directory hit push_state/fetch_now first and are refused. R2 says the default directory confirms itself "the first time it would sync … or act". The Design also never says who confirms R9's empty directory before `fetch_now` raises. Fix: make the low-level guards `settle` the default directory (push_state already takes `scope`, state_ref.py:406-416; fetch_now takes `scope`, triage_cmd.py:489), or `settle` first in those commands. Also state that drive pass confirms an empty directory before calling fetch_now.

<!-- fr:journal kind=finding scope=spec id=s2 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · A default directory copied under a HOME with a new host id confirms itself and creates a new branch in the live state repo

target: spec
check: consistency
evidence: spec §Design "The record" ("a home copied to another host mints another id, and its push would otherwise create a new branch"), §Limits bullet 2 ("when the host id was copied with it"), R2; scope_config.py:81-85 (scope_id = hash(name, host_id)); state_ref.py:248-251 (_write_base records the ref, with the old scope id); state_ref.py:339-345,406 (no base for the new ref, so push_state creates it with expected_old None)
scope: the spec claims the scope-id check closes this path, and it does not
The scope-id check only applies when a `.state-writer` exists. A pre-upgrade copy of the default directory carries none. Placed at the default path of another HOME (a synthetic-HOME preview), it confirms itself under R2 with the newly minted scope id. It then fetches nothing and pushes `fr-triage/<new id>` to the live state repo. Limits suggests this happens only when the host id was copied too. Fix: refuse R2 self-confirmation when `.state-ref` records a ref of another scope id, or state the gap truthfully in Limits.

<!-- fr:journal kind=finding scope=spec id=s3 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · `drive failures --file --yes` writes the forge and is missing from the acting list

target: spec
check: codebase
evidence: spec §Design acting list; R6; triage_drive_cmd.py:843-920 (drive_failures_command files issues and comments in the state repo or the scope's repo via file_failures(..., write=yes) and save_filed)
scope: R6's promise (no forge write from a copy) is left open by this change's list
With `--file --yes` this command files and comments on forge issues from the resolved state directory. It is not in the Design's acting list, so an unconfirmed copy can still write to the forge. Add `drive failures` with `--file --yes` to the list and to P1.T3.S1's parametrised test.

<!-- fr:journal kind=finding scope=spec id=s4 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R6 gates acts only when the directory records a state repo: copies of local-only scopes still dispatch, merge and drive

target: spec
check: decisions
evidence: q2-acts ("drive, dispatch, merge, cancel, lease and queue refuse with exit 2 before acting", no state-repo condition); q3-publish (applies "even with no state repo"); spec R6 and §Design "The boundary" ("When it is true and the directory records a state repo")
scope: unsure whether the operator meant q2 to cover local-only scopes; tagged in scope because the narrowing is unrecorded
The spec narrows q2 to directories that record a state repo. A copy of a local-only scope, or of a `--dir` outside any clone that has not recorded one, can still write forge labels and comments and start runner sessions. Limits does not mention this. q1 already accepts one confirmation per custom directory, and the default directory confirms itself, so gating acts regardless of state repo costs no legitimate writer more than q1 allows. Either drop the condition, or record the narrowing and its reason in Limits.

<!-- fr:journal kind=finding scope=spec id=s5 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The "--yes means acting" list refuses commands that write only local state

target: spec
check: consistency
evidence: R4/R6 (a command that only edits local state runs with a notice); §Design list ("batch create, edit, cancel … each with its --yes"); triage_batch_cmd.py:852-865 (cancel --orphaned writes only the event); :883-884 (touches_forge false for an undispatched, unclaimed, waveless batch); :718-720 (create claims only when --wave is set)
scope: the list is this change's; minor
`batch cancel --orphaned --yes`, a cancel that reaches no forge, and `batch create --yes` without `--wave` write only judgements.yaml. R6 as written lets them run, but the list refuses them. Either pass `acts` only when the command would write to the forge or a runner, or say in R6 that `--yes` counts as acting.

<!-- fr:journal kind=finding scope=spec id=s6 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · state_home's _kind counts .state-writer as state, which breaks the R18 move and can trip refuse_older

target: plan
check: codebase
evidence: state_home.py:396-407 (_lockish, _kind: any name other than .git or a lock makes a cache "s1", or "older" without .git); :222 (s1 goes to _reconcile, which refuses when the durable files differ); :112-134 (refuse_older); :541,557 (_install compares _kind); plan P1.T1.S2 names only _Skip and _keep_all; triage_batch_cmd.py:1394 and triage_state_cmd.py:314 (prepare=False resolutions)
scope: the new file causes this regression in the existing move
Take a default cache holding only `.git` and `.state-writer`, for example after `state writer --yes` on a fresh default directory. `_kind` reads it as "s1" instead of "empty", so a later move from an old clone reconciles and refuses. A `.state-writer` written before `.git` exists (a settle reached through a prepare=False resolution) makes the cache "older", and every later command is refused by refuse_older. Fix: `_kind` (and the `seen` comparison in `_install`) ignore WRITER_FILE, and confirm/settle never create a directory or write into one that is not yet a repository. Add both to P1.T1.S2 with tests.

<!-- fr:journal kind=finding scope=spec id=s7 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · release_lease_ref: 'raise' and 'returns nothing' contradict, and it has no Scope to build the command text

target: spec
check: consistency
evidence: §Design "The boundary" bullet 2 (push_state and release_lease_ref "raise StateWriterUnconfirmed (R5)", then "release_lease_ref keeps its contract and returns nothing"); R5 ("refused with the same text"); state_ref.py:526-533 (takes scope_id, not Scope); triage_cmd.py:462-486 (release_now has the Scope and already turns TriageError into "nothing")
scope: internal contradiction in this change's design
One bullet says release_lease_ref both raises and returns. The `StateWriterUnconfirmed` text needs the scope's `--repo`/`--org`, which release_lease_ref cannot build from a scope id. State that it returns `("nothing", <text>)`, and say where the text comes from (a new parameter, or release_now building it).

<!-- fr:journal kind=finding scope=spec id=s8 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Design shape omits files the Design changes and the no-state-repo publish withholding

target: spec
check: consistency
evidence: §Design shape (names triage_cmd.py, triage_state_cmd.py, triage_kanban_cmd.py, triage_drive_loop.py); §Design (acts= passed from batch, claim, queue, lease and drive commands; drive pass confirms an empty directory); R7, R11; triage_batch_cmd.py:691,757,843,1408,1470,1549; triage_claim_cmd.py:119,144,239,391; triage_queue_cmd.py:209,407,452,541; triage_drive_cmd.py:146-170,500-514,720
scope: the picture must match the Design text
The tree leaves out triage_batch_cmd.py, triage_claim_cmd.py, triage_queue_cmd.py and triage_drive_cmd.py, where the `acts=` call sites and drive pass's R9 confirmation land, and the R11 pages. The sequence's "no state repo -> as before" branch hides R7: publish and alert are withheld in an unconfirmed directory even without a state repo. Add the files and that branch.

<!-- fr:journal kind=finding scope=spec id=s9 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · A running host driver on a custom --dir restarts onto this fr after merge and stops with exit 2

target: spec
check: decisions
evidence: brief ("Keep intentional custom scopes and driver publication working"); q1-authorise; triage_batch_cmd.py:2057-2064 (_exec, gh#998: the driver restarts on the fr post_merge installs); wave_driver.py:191 (restart_to); spec R6 (batch drive --yes acts), R11 (docs only); plan has no ops step
scope: unsure whether the operator's own live scopes use a custom --dir; tagged in scope because the driver's self-restart makes the failure automatic, not something the operator triggers
When this change lands, a looping driver restarts itself into the new code. Its new process runs `batch drive --yes` in an unconfirmed custom directory, so it exits 2 and the driver stops. The spec only documents the one-time command. Either say what the restarted driver does (for example, its refusal's resume line names `fr triage state writer`), or add an ops step to confirm the operator's live custom-dir scopes before the merge.

<!-- fr:journal kind=finding scope=spec id=s10 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · A third "settle" on the same call path

target: spec
check: codebase
evidence: §Design "settle(scope, state_dir)"; state_home.py:153 (state_home.settle, the R18 move, called from model.state_dir at model.py:352); triage_cmd.py:663,806 (collect_into settle=True decides the state repo)
scope: the new name is this change's; maintainability only
resolve_state_dir would call `state_home.settle` (through state_dir) and `state_writer.settle`, next to collect's `settle=True`. These are three unrelated meanings on one path. A distinct name (for example `writer_refusal` or `confirm_default`) avoids misreading.

<!-- fr:journal kind=finding scope=spec id=s11 created=2027-01-02T13:00:25+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Plan: tasks 4 and 5 break the TDD shape, and R9's explicit-fetch clause has no test

target: plan
check: plan
evidence: 01.yaml P1.T4 (RED then GREEN, no refactor, no reason); P1.T5 (no RED/GREEN/REFACTOR, no reason); P1.T2.S3 (keeps fetch_state unguarded, no test); spec R9 second sentence
scope: the plan's own shape and coverage
Task 4 has no refactor step and task 5 has none of the three phases, and neither gives a reason. No step tests that `fr triage state fetch` restores into an unconfirmed directory without confirming it. Add refactor steps (or a reason for skipping them) and a RED step for that clause.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2027-01-02T13:00:25+00:00 -->
### spec-plan-review-1 · review · independent spec+plan review: 11 findings

findings: s1 s2 s3 s4 s5 s6 s7 s8 s9 s10 s11 (all in scope)
verified:
- packages/fr/src/fr/commands/triage_cmd.py:252 — resolve_state_dir(scope, dir_override, workspace, *, sync, prepare, locked)
- packages/fr/src/fr/commands/triage_cmd.py:306 — _sync_with_ref; fetches only with a state repo and a clone; defers push via call_on_close
- packages/fr/src/fr/commands/triage_cmd.py:365 — _push_if_changed reloads durable, so a first collect's state repo is pushed
- packages/fr/src/fr/commands/triage_cmd.py:436,462,489 — push_now, release_now, fetch_now; fetch_now only from triage_drive_cmd.py:504 and wave_driver_reach.py:351 (drivers)
- packages/fr/src/fr/commands/triage_cmd.py:1057 — _load_state(scope, dir_override, workspace, *, read_only, locked)
- packages/fr/src/fr/commands/triage_cmd.py:1618-1667 — overview stores a snapshot (latest 30 kept)
- packages/fr/src/fr/triage/state_ref.py:55,93 — REF_FILES allowlist (carries no dotfile), BASE_FILE .state-ref
- packages/fr/src/fr/triage/state_ref.py:310,406,526 — fetch_state, push_state (has scope), release_lease_ref (scope_id only); the only state-branch pushes (push_ref_cas at :468,478,570)
- packages/fr/src/fr/triage/state_sync.py:67 — DURABLE_FILES export allowlist
- packages/fr/src/fr/triage/state_home.py:411,437 — _Skip and _keep_all exist
- packages/fr/src/fr/triage/model.py:302,310 — legacy_state_dir ~/.cache/fr/triage/<scope>; state_dir returns --dir as given
- packages/fr/src/fr/triage/scope_config.py:81 — scope_id hashes the name with host_id
- packages/fr/src/fr/triage/scope_config.py:194,224 — publish_board, run_alert
- packages/fr/src/fr/triage/drive_errors.py:91,124 — REFUSALS table and classify (a TriageError otherwise turns into a transient failure)
- packages/fr/src/fr/commands/triage_kanban_cmd.py:815 — publish(scope, target, board, failures); the single gate for callers at :1030, :1092 and triage_drive_loop.py:500
- packages/fr/src/fr/commands/triage_kanban_cmd.py:256 — scope_args, --dir made absolute
- packages/fr/src/fr/commands/triage_drive_loop.py:608-636 — _notices/alert_command, the driver's only alert reader
- packages/fr/src/fr/commands/triage_batch_cmd.py:670,722,827,1359,1437,1700,1790,2372 — create/edit/cancel/replace/dispatch/adopt/merge/drive exist, --yes on each
- packages/fr/src/fr/commands/triage_claim_cmd.py:134,225,317,370 — claim sync/take/release and scope retire, --yes
- packages/fr/src/fr/commands/triage_queue_cmd.py:172,396,426,503 — queue add/remove (always write and push_now), retry/release (--yes)
- packages/fr/src/fr/commands/triage_drive_cmd.py:146,457,696 — lease take --yes, drive pass, drive record
- packages/fr/src/fr/commands/triage_state_cmd.py:293,387,419,465 — reconcile-closeout, state push/fetch/import; state_app exists for a new `writer` verb
- tests/unit/test_triage_state_ref_sync.py, tests/integration/test_scenarios.py, tests/scenarios/fixtures/cloud-triage-state/, scripts/sync-{opencode,hermes,readme}.py, docs/explainers/fr-triage.md, plugins/super-fr/skills/fr-triage/SKILL.md — exist; scenarios already serve a local bare remote through insteadOf (cloud-triage-driver-lease.sh:34)

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-02T13:00:25+00:00 lens=security step=spec-plan-review -->
### lens-security-1 · lens · The feature is a trust boundary between a copied directory and the real writer; every path to the branch, the forge and a runner must hold

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Low-level guards use refusal, not settle, so the default directory is refused on paths that skip _sync_with_ref

Fixed in the spec: push_state, fetch_now and release_now ask writer_refusal, which confirms the default directory; drive pass confirms an empty directory before its fetch.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: A default directory copied under a HOME with a new host id confirms itself and creates a new branch in the live state repo

Fixed in the spec: a default directory whose .state-ref records another scope id does not confirm itself (R2); Limits states the case that stays open.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: `drive failures --file --yes` writes the forge and is missing from the acting list

Fixed in the spec: drive failures with --file --yes is an acting command.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R6 gates acts only when the directory records a state repo: copies of local-only scopes still dispatch, merge and drive

Fixed in the spec: R6 no longer depends on a state repo, as the operator answered in question 2.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The "--yes means acting" list refuses commands that write only local state

Fixed in the spec: cancel --orphaned does not act, and R6 says that the --yes of create and edit asks for claims.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: state_home's _kind counts .state-writer as state, which breaks the R18 move and can trip refuse_older

Fixed in the spec, which the phase implements: state_home does not see the file in _kind, _Skip, _keep_all and the _install comparison (R10).

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: release_lease_ref: 'raise' and 'returns nothing' contradict, and it has no Scope to build the command text

Fixed in the spec: release_lease_ref returns nothing with the reason and never raises; release_now adds the command.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Design shape omits files the Design changes and the no-state-repo publish withholding

Fixed in the spec: the shape names the command files, the pages and the publish branch.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: A running host driver on a custom --dir restarts onto this fr after merge and stops with exit 2

Fixed in the spec: a driver that restarts itself on an unconfirmed custom directory stops before it acts and its resume line names the command. No op: fr before this release has no such command, and this run may not read live scopes.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: A third "settle" on the same call path

Fixed in the spec: the function is writer_refusal.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2027-01-02T13:00:25+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Plan: tasks 4 and 5 break the TDD shape, and R9's explicit-fetch clause has no test

Fixed in the spec: the Design names the test for the explicit fetch. The refactor half needs no plan change: fr-plan takes the reason for a task with no refactor step in the step record of the phase, whose resolve enforces it.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2027-01-02T13:01:21+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  triage-confirmed-writer-publishes: none
  triage-preview-copy-cannot-act: none
  triage-preview-copy-isolated: none
row_kinds:
  triage-confirmed-writer-publishes: candidate
  triage-preview-copy-cannot-act: candidate
  triage-preview-copy-isolated: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2027-01-02T17:50:05+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate scenario runs the real CLI against a disposable local remote before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
