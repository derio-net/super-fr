<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-cloud-worker-adoption

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-28T00:40:53+00:00 input=true -->
### brief · discovery · Batch cloud-worker-adoption: adopt a disposable Cloud worker checkout only with explicit authority (super-fr#2289)

Batch note: Cloud worker reported a primary checkout already on its assigned branch. Cloud
defaults to worktree and isolation/local.py asks git for another checkout of that branch.
The worker did not reach implementation. Container evidence in the child is unknown.
Require an independently verifiable, worker-only handoff bound to the session, checkout,
revision, branch and lifetime. Keep base guards and existing modes intact. Verify fresh and
resumed workers and require a supervised disposable Cloud walk; no standing coordinator.

Rationale: implement #2289 independently of the launcher. Trusted worker-only authority and
binding, guard parity, a supervised disposable Cloud walk; no weakening the base guard or
simulating container evidence. No standing Cloud coordinator, consumer changes, live
dispatch or cleanup without operator permission. Surface any required trust or verification
decision. Leave PR draft; do not approve or merge.

Issue #2289, requested behavior: (1) define a trusted explicit handoff for a disposable
worker that owns a single checkout, who can issue it and how to verify it independently of
the project and worker, bound to role, session, repository/checkout, revision, branch and
lifetime; not OS confinement; reject unverifiable or mismatched handoffs before work; no
marker-only, cloud-variable-only or synthetic container evidence. (2) With valid authority
and the branch checked out, `fr isolation up` binds the primary checkout in place and run
start, preflight, edits, exec and phase agents use it; no second product worktree, branch
reset, forced checkout or guard escape; quiet worktrees stay separate. (3) Selection, marker
validation, session binding, run entry and guards agree; cover an ordinary base clone, driver
session, copied/stale grant, wrong repo/session, branch drift, a second branch request; keep
Docker-backed external behavior covered. (4) Exercise fresh and resumed workers plus a
supervised Cloud walk through draft delivery; verify push destination, no base/foreign
edits, ownership of teardown; record unsupported lifecycle operations.
The issue also reports a base-shell refusal of `fr cloud doctor`: check the ordering, do not
broadly relax the base guard.

<!-- fr:journal kind=decision scope=spec id=d1-authority created=2026-12-28T00:40:53+00:00 decided_by=operator -->
### d1-authority · decision · What proves a worker may use its checkout: a signed grant

Question 1. Operator chose: a grant naming role, session, repo, checkout, revision, branch and expiry, signed with an SSH key the worker never has, checked against public keys on the protected fr-config branch. Rejected: an unsigned state-branch record (the worker's own credentials can write it) and no adoption.

<!-- fr:journal kind=decision scope=spec id=d2-signer created=2026-12-28T00:40:53+00:00 decided_by=operator -->
### d2-signer · decision · Who may sign: only the operator now; the Router should be able to later

Question 2, free text: 'only me for now but later the Router should be able to invoke Cloud worker sessions.' Checked against the epic: the Router is the unbuilt part of S4. Signers are a list, so enrolling it is one reviewed line; this change signs only at a person's terminal. No second round needed.

<!-- fr:journal kind=decision scope=spec id=d3-lifetime created=2026-12-28T00:40:53+00:00 decided_by=operator -->
### d3-lifetime · decision · Grant lifetime: 24 hours by default, 72 hours at most

Question 3. After expiry the guards refuse until a new grant; no work is lost.

<!-- fr:journal kind=decision scope=spec id=d4-guards created=2026-12-28T00:40:53+00:00 decided_by=operator -->
### d4-guards · decision · Claude Code accepts grants; OpenCode, omp and Hermes refuse them

Question 4. Only Claude Code Cloud sessions have the session id a grant binds to. Tests pin the refusal in the other three.

<!-- fr:journal kind=decision scope=spec id=d5-verification created=2026-12-28T00:40:53+00:00 decided_by=operator -->
### d5-verification · decision · Verification: candidate scenarios, and the supervised Cloud walk before merge on a pre-release

Question 5. The PR stays draft until the operator walked it. The operator's public key must be in the walk repo's fr-config first.

<!-- fr:journal kind=decision scope=spec id=d6-doctor-order created=2026-12-28T00:40:53+00:00 decided_by=operator -->
### d6-doctor-order · decision · The refused `fr cloud doctor` is fixed in the brief, not in the guard

Found in the code: the shell guard already allows a leading `cd /tmp`, so the preflight runs from there. The guard allows no new command.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-28T00:40:53+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The change adds a way for a session to gain write authority over a primary checkout

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-28T00:50:02+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Branch drift voids the grant in the shell guard too, so the shell cannot stay open (R7 vs R8)

check: consistency
target: spec
evidence: spec R7 (grant holds only while "the checked-out branch" is the named one and HEAD descends from the revision), R8 ("the shell stays open so that the worker can switch back"), Design "The guards" (`_fr_marker_valid` "gets a `granted` case that checks R7"); plugins/super-fr/hooks/fr-isolation-guard.sh:90 (`fr_isolation_marker_valid "$rroot"` is what opens the shell in a primary checkout), plugins/super-fr/hooks/lib/fr-isolation-decision.sh:848-852 (`fr_isolation_marker_valid` → `_fr_marker_valid`), :596-625 (worktree case leaves branch out of validity), :802-814 (drift is a separate check, worktree mode only)
scope: the contradiction is inside this spec's own requirements and design
If `_fr_marker_valid`'s granted case checks the whole of R7, branch included, then after a `git checkout -b` the marker is invalid. The shell guard then treats the adopted primary checkout as a base clone and refuses, so `git switch` back is refused too, which contradicts R8. Worktree mode avoids this by keeping drift out of the validity predicate and judging it in `fr_isolation_drift_reason`. The spec should say that the branch (and the ancestry check, which a branch switch can also break) is judged as drift, outside the predicate the shell guard calls, and that `marker.valid_workspace` and the edit guard do the same, so that R7's "the refusal names it" still holds.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-28T00:50:02+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R2's protection read and tip fetch do not resolve owner/repo through the Cloud git proxy the spec itself names

check: codebase
target: spec
evidence: spec Design "The grant" ("a Cloud origin may go through a local proxy"), "Who may sign" (`fetch_tip`, then `require_protected`); packages/fr/src/fr/config/protection.py:385-407 (`_target` takes the slug from `fr._hosts.origin_slug`), :432-462 (`protection_of` uses the GitHub reader only when `trust.origin` matches, else a client built from the product's origin), :584-588 (`_check_origin` compares the same slug); packages/fr/src/fr/_hosts.py:101,140-154 (`_REMOTE_PATH_RE` returns the WHOLE path, not the last two segments); packages/fr/src/fr/config/trust.py:17-37 (`origin` accepts github.com URLs only); packages/fr/src/fr/triage/gitseam.py:834-840 (`repo_of_url`, last two segments, not lower-cased)
scope: the spec makes adoption depend on these reads in exactly the environment whose origin it says is proxied; unsure whether a proxy origin reaches this code path, so tagged in
The spec handles the proxy only for the grant's `repo` field, via `repo_of_url`. Adoption also calls `fetch_tip`/`require_protected`, which key on `origin_slug` (the full URL path) and `trust.origin` (github.com only). For a proxied origin such as `http://…@127.0.0.1:<port>/git/<owner>/<repo>` (shape inferred, not seen in the repo), the forge would be asked about the wrong repo or host, so R2 would refuse every Cloud worker. The spec should say how the protection read and the origin check identify the repository behind the proxy, and the candidate scenarios should use an origin shaped like the proxy. Note that `repo_of_url` does not lower-case; the spec's own lower-casing is an extra step.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-28T00:50:02+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · `cd /tmp && fr cloud doctor` silently turns the agents and merge_method checks into passes

check: codebase
target: spec
evidence: spec R15, Design "The worker's brief", decision d6-doctor-order; packages/fr/src/fr/commands/cloud_cmd.py:29 (`cloud.check(repo_root=cloud.repo_root_of())`, from cwd); packages/fr/src/fr/cloud.py:302-313 (`repo_root_of` → None outside a repo), :186-187 (agents: "not in a git repository: nothing to check", ok=True), :231-232 and :257-258 (merge_method: "merge methods unknown", ok=True)
scope: the regression comes from the brief change this spec makes
Run from /tmp, the doctor no longer sees the repo. Its `agents` check (the repo's `agents` artifact) and its `merge_method` check (gh#1100) report ok without checking anything, so the worker's first step loses two of its six checks. d6 allows the fix to live in the brief and not the guard. Keeping the checks needs a way to name the repo from /tmp, for example `fr cloud doctor --repo <checkout>` (a leading `cd /tmp` already admits the rest of the line). The spec should name that option, and the Design shape should list `commands/cloud_cmd.py`.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-28T00:50:02+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · gc's never-reap rule is keyed on `external` only; a `granted` record falls through to the reaping path

check: codebase
target: spec
evidence: spec R13 ("`gc` reports the checkout and never removes it"); packages/fr/src/fr/isolation/gc.py:208-212 and :290-291 (`if recorded_mode(state) == "external": … skipped`), :224-247 (otherwise casts `target_for_state(...)` to LocalWorktreeDevcontainerTarget and calls `_reap_hazard` / `down`)
scope: R13 is this spec's requirement, and neither the Design nor the Design shape names the module that decides it
Both gc paths skip only records whose mode is `external`. A `granted` record would be classified merged or stale and passed through the cast to `_reap_hazard` and `down` on a GrantedTarget, which lacks those methods (an exception, reported as `reap-failed`), or reaped outright if GrantedTarget grows them. The Design should say that gc classifies `granted` as it does `external`, and `isolation/gc.py` belongs in the Design shape.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-28T00:50:02+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R13's refused-operation list names `stats` as a command and misses `--push-check` and `verify-merge`

check: codebase
target: spec
evidence: spec R13; packages/fr/src/fr/commands/isolation_cmd.py:493-576 (`restart`, `rebuild`, `stop`, `status`; no `stats` command), :580-585 (`status --stats`), :587-594 (`status --push-check`), :1005 (`verify-merge`), :230-247 (`_refuse_external` / `_refuse_no_docker_status_extras` test `isinstance(target, ExternalTarget)`), :92-100 (`_worktree_ops` is a bare cast)
scope: the requirement and the design of its refusals belong to this change
`stats` is the `status --stats` option, not a command. `status --push-check`, `verify-merge` and the worktree-only operations are refused today only by type checks against ExternalTarget. A GrantedTarget would pass those checks and reach `_worktree_ops`'s cast, which fails with an AttributeError instead of a reason. R13 should list the real surfaces (`restart`, `rebuild`, `stop`, `status --stats`, `status --push-check`, `verify-merge`), and the Design should say the refusals key on the granted mode.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-28T00:50:02+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · A new YAML case table duplicates the existing shared isolation-decision JSON table

check: codebase
target: spec
evidence: spec Design "The guards" (`tests/fixtures/isolation/grant-cases.yaml` (new) drives Python and the shell library); tests/fixtures/isolation-decision-cases.json (existing), tests/unit/test_isolation_decision_cases.py:3,32, packages/fr-harness-core/test/decision-cases.test.ts:2,24; plugins/super-fr/hooks/lib/fr-isolation-decision.sh:157-201 (the hook library reads JSON only, via python3 or jq)
scope: the spec introduces a second convention where one already exists
The repo already has one table that every engine (Python and TypeScript) must decide alike. Adding a second, in a different format and directory, splits that convention, and the TypeScript engine would not be held to refusing granted markers by the shared cases (R11). Putting the granted cases in `tests/fixtures/isolation-decision-cases.json` covers Python, the shell library and harness-core with one table and needs no YAML reader on the shell side.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-28T00:50:02+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The Design shape omits files the Design and Requirements change

check: consistency
target: spec
evidence: spec `## Design shape` vs Design "Adoption" ("A usage file records a granted checkout as `external`") and R18; packages/fr/src/fr/usage/capture.py:85-92 (returns `recorded_mode` as is), packages/fr/src/fr/usage/file.py:51 (closed `Mode`), packages/fr/src/fr/isolation/gc.py:208,290; docs/cloud-setup.md (the operator page R18 needs); plugins/super-fr/rules/fr-isolation-required.md, .claude/rules/fr-isolation-required.md, .opencode/instructions/fr-isolation-required.md (each lists the marker modes and says any other mode fails closed)
scope: the shape is the spec's picture of this change, and it draws less than the text promises
The Design says usage capture maps `granted` to `external`, but `usage/capture.py` is not in the shape. Without the change it would write `granted` into a closed vocabulary. gc (s4), the operator page that R18 requires (`docs/cloud-setup.md`, or whichever page is meant: the spec names none), and the three copies of the isolation rule that list the valid modes are missing too. Add them to the shape, and name the documentation page in R18 or the Design.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-28T00:50:02+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The `granted` state record names no `profile`, so the legacy mode inference can misroute it

check: codebase
target: spec
evidence: spec Design "Adoption" ("the state record's `target` is `granted`"); packages/fr/src/fr/isolation/types.py:29 (`IsolationMode` Literal), :52-58 (an older fr may drop `target` when it rewrites the file), :86-100 (`recorded_mode` falls back to `profile`: `host`→worktree, `external`→external, anything else→devcontainer)
scope: the record's shape is defined by this change; unsure how likely a rewrite by an older fr is in Cloud, so tagged in
The comment in types.py says a missing `target` is a permanent case, inferred from `profile`. A granted record whose `profile` is anything but `external` would then route to the devcontainer target, which owns and tears down its worktree, and here the worktree is the primary checkout. The spec should name the `profile` sentinel a granted state records, so the fallback fails closed (for example `external`, which routing refuses without container evidence) or reaches a granted-aware case.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-28T00:50:02+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · `## Verification` sets no gate for a change that creates write authority

check: consistency
target: spec
evidence: spec `## Verification` (no `gate:` line; artifacts.gates is on in /tmp/fr-settings-2289.json); lens-security-1 in the spec journal; fr/features/2026-12/fr-writer-trust/spec.md:44 (`gate: security` on a sibling trust change); docs/verification-strategies.md:86-93 (an absent gate means `none`)
scope: unsure whether a gate is required here; tagged in because the change hands sessions write authority and every sibling 2026-12 spec states its gate
With no `gate:` line the run's gate is `none`, so after merge nobody is required to act on a change that gives sessions write authority over a primary checkout. The candidate scenarios and the pre-merge walk check behaviour, not the trust model. State the intended gate explicitly, for example `gate: security` as fr-writer-trust does, or `gate: developer`, so the choice is recorded.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-28T00:50:02+00:00 -->
### spec-review · review · independent spec review: 9 findings

verified:
- fr/features/2026-12/batch-cloud-worker-adoption/spec-journal.md — decisions d1–d6 read; R1–R18 honour them (signed SSH grant on protected fr-config, operator-only signer list, 24h/72h, Claude Code only, candidate + pre-merge pre-release walk, doctor fixed in the brief)
- packages/fr/src/fr/isolation/marker.py:70 — `marker_mode_holds`
- packages/fr/src/fr/isolation/marker.py:144 — `valid_workspace`
- packages/fr/src/fr/isolation/routing.py:24 — `target_for_state`, external fails closed
- packages/fr/src/fr/isolation/types.py:29 — `IsolationMode`; :704 `Target` protocol
- packages/fr/src/fr/isolation/external.py:64 — `ExternalTarget`
- packages/fr/src/fr/isolation/mode.py:36 — `creation_mode` (Cloud defaults to worktree)
- packages/fr/src/fr/commands/isolation_cmd.py:54-76 — `_target` selection; :174 `_up_target`; :327 `up`
- packages/fr/src/fr/run/workspace.py:54-105 — `ensure_run_workspace` uses `marker_mode_holds` and `_target`
- packages/fr/src/fr/config/protection.py:492 — `require_protected`; :516 `fetch_tip`
- packages/fr/src/fr/config/trust.py:1,293 — owner snapshot (`snapshot`), not forge enforcement
- packages/fr/src/fr/triage/gitseam.py:834 — `repo_of_url` (last two segments, no `.git`)
- packages/fr/src/fr/triage/batch_dispatch.py:110 — `_cloud_preflight`
- packages/fr/src/fr/data/cloud-setup.sh:8-17 — apt-get install loop for missing tools
- packages/fr/src/fr/ops/apply.py:71-93 — `fr ops apply` confirms on /dev/tty
- packages/fr/src/fr/cloud.py:33,62 — `CLAUDE_CODE_REMOTE` detection (CLAUDE_CODE_REMOTE_SESSION_ID is new; only the live walk can confirm it)
- packages/fr/src/fr/usage/file.py:51 — closed usage `Mode` vocabulary
- plugins/super-fr/hooks/lib/fr-isolation-decision.sh:596 — `_fr_marker_valid`; :802 `fr_isolation_drift_reason`; :198 `fr_json_file_field` (dotted paths); :217 `fr_git_resolve`
- plugins/super-fr/hooks/fr-isolation-required.sh:86 and plugins/super-fr/hooks/fr-isolation-guard.sh:90,204 — the Claude Code entry scripts; `cd /tmp` is an allowed prefix
- plugins/super-fr/hooks/hermes/fr-isolation-guard.sh:21-33 — Hermes sources the same library from its own entry script
- packages/fr-harness-core/src/marker.ts:466-477 — unknown mode fails closed; packages/fr-harness-core/test/marker.test.ts and guard-verdicts.test.ts exist
- spec `## Test Plan` heading exact; acceptance.yaml rows link R2,R3,R5–R10,R12–R14

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-28T00:50:02+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · Python, the two shell guards and harness-core must agree over many grant cases

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-28T00:50:02+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Branch drift voids the grant in the shell guard too, so the shell cannot stay open (R7 vs R8)

R8 defines drift (branch, ancestry) apart from authority; the shell guard's granted case leaves drift out, up, edits and the workspace check refuse on it.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-28T00:50:02+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R2's protection read and tip fetch do not resolve owner/repo through the Cloud git proxy the spec itself names

The signers module finds the repo itself (github.com URL, or a loopback URL in a Cloud session), reads the rule and the tip from github.com and compares the fetched commit with it. The unmeasured origin form is said to be unmeasured and is recorded by the walk.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-28T00:50:02+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: `cd /tmp && fr cloud doctor` silently turns the agents and merge_method checks into passes

The doctor gets --repo; R15, the brief design and the shape say so.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-28T00:50:02+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: gc's never-reap rule is keyed on `external` only; a `granted` record falls through to the reaping path

The design says gc skips a granted record where it skips an external one; gc.py is in the shape.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-28T00:50:02+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R13's refused-operation list names `stats` as a command and misses `--push-check` and `verify-merge`

R13 lists the real surfaces, and the design keys the refusals on the mode.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-28T00:50:02+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: A new YAML case table duplicates the existing shared isolation-decision JSON table

The new table is dropped; the granted cases go into tests/fixtures/isolation-decision-cases.json, which also holds marker.ts.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-28T00:50:02+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The Design shape omits files the Design and Requirements change

capture.py, gc.py, cloud_cmd.py, the rule and both pages are in the shape; R18 names the page.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-28T00:50:02+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The `granted` state record names no `profile`, so the legacy mode inference can misroute it

The record's profile is `external`, whose route refuses a marker of another mode.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-28T00:50:02+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: `## Verification` sets no gate for a change that creates write authority

gate: security is stated, as the sibling trust change does; it is recorded and does not hold the close-out.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-28T00:50:36+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  cloud-grant-adopts-checkout: security
  cloud-grant-live-walk: none
  cloud-grant-operator-signs: security
  cloud-grant-refuses-unproven: security
  cloud-grant-teardown-ownership: security
row_kinds:
  cloud-grant-adopts-checkout: candidate
  cloud-grant-live-walk: prerelease
  cloud-grant-operator-signs: candidate
  cloud-grant-refuses-unproven: candidate
  cloud-grant-teardown-ownership: candidate
run_gate: security
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption-p2 created=2026-12-28T00:52:30+00:00 -->
### phase-split-2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption-p2 · decision · review-size: the shell guards are a second engine on a trust boundary and need a review of their own, against a finished Python check

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption-p1 created=2026-12-28T00:52:38+00:00 -->
### tier-2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption-p1 · decision · A new path to write authority over a primary checkout, used by every isolation command

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption-p2 created=2026-12-28T00:52:46+00:00 -->
### tier-2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption-p2 · decision · Changes the edit and shell gates that every Claude Code session relies on

<!-- fr:journal kind=owed scope=spec id=cloud-grant-live-walk-owed created=2026-12-28T22:47:23+00:00 -->
### cloud-grant-live-walk-owed · owed · Walk the worker grant in a real disposable Cloud session before PR 2296 merges

owed_key: row:cloud-grant-live-walk

The operator walks tests/scenarios/cloud-grant-live.sh with a pre-release of the branch feat/batch-cloud-worker-adoption, before the merge. It covers a fresh worker, a resumed worker and a rebuilt machine, up to a draft pull request on a disposable repository. The operator's public key must first be in that repository's .fr/worker-signers. Only a real session shows the origin the Cloud proxy gives, the session id the hooks see, and whether a rebuilt machine keeps the same path. The script starts nothing and removes nothing itself. The pull request stays a draft until the walk passes. Discharge: record the walk on the row cloud-grant-live-walk, then resolve this entry fixed.

<!-- fr:journal kind=finding scope=spec id=cloud-grant-live-walk-owed-resolved created=2026-12-28T22:47:52+00:00 state=open resolves=cloud-grant-live-walk-owed filed_as=derio-net/super-fr#2299 -->
### cloud-grant-live-walk-owed-resolved · finding [filed → derio-net/super-fr#2299] · resolves cloud-grant-live-walk-owed: Walk the worker grant in a real disposable Cloud session before PR 2296 merges

Filed at deliver as derio-net/super-fr#2299; still owed until discharged.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-28T23:16:59+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the supervised Cloud walk runs before the merge, on a pre-release.

Reason: the step declares nothing to walk (recorded at deliver, R10)
