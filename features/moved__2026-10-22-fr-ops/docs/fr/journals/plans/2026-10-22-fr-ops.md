<!-- fr:journal-schema=5 -->
# Journal: 2026-10-22-fr-ops

<!-- fr:journal kind=decision scope=plan id=plan-shape created=2026-10-22T06:51:07+00:00 -->
### plan-shape · decision · Four agentic phases, one per ask; no manual phase

P1 read model + artifact kinds (skeleton, hard), P2 write side + helpers (standard),
P3 gates/deliver (hard, depends on P1 only), P4 DevOps stage + skill + docs (hard).
No [manual] phase: the live walk is the spec's [devops] Test Plan step. The frank
follow-up issue, the sr-22 filing and the explainer .html regeneration happen at deliver.

<!-- fr:journal kind=decision scope=plan id=p1-refactors-folded-into-green created=2026-10-22T07:56:12+00:00 phase=1 -->
### p1-refactors-folded-into-green · decision · The T2-T5 refactor shapes were built in directly, not as a second pass (phase 1)

The shared R1 field mixin (`_OpFields`), the reuse of fr.spec's fence regex
(now public as `FENCE_RE`), the one `OP_BODY_KEYS` constant and the single
`StatusRow` renderer were written as the GREEN code rather than duplicated
first and cleaned after. A later cleanup in phase 1 also folded the loader's
two YAML-error paths into `_yaml_error` and the journal validator's two
stamp-floor checks into one loop.

<!-- fr:journal kind=decision scope=plan id=p1-op-body-keys-in-journal-model created=2026-10-22T07:56:12+00:00 phase=1 -->
### p1-op-body-keys-in-journal-model · decision · OP_BODY_KEYS, op_body and op_fields live in fr.journal.model beside OWED_FIELDS (phase 1)

The writer (`op_body`, used by `fr.ops.evidence.record_op`) and the fold
(`op_fields`, used by `fr.ops.evidence.fold`) read the one constant. `op_body`
refuses an unknown key, a missing op/result, an unknown result and any
multi-line value. Appending an `op` entry stamps an older journal at the
current version in the same write (`_at_current_stamp`, formerly
`_at_owed_stamp`).

<!-- fr:journal kind=decision scope=plan id=p1-status-semantics created=2026-10-22T07:56:12+00:00 phase=1 -->
### p1-status-semantics · decision · How fr ops status reads the less obvious cases (phase 1)

`check: proof` reports DONE (proof), a label beside checked/attested/legacy.
A legacy `status: done` closes the op before any probe runs. `na_if` and
`escalate` run once with no identity env; `check` runs once per identity.
An op with `disables` never runs `na_if`. ESCALATE applies to OPEN,
UNVERIFIABLE and CANNOT-VERIFY, never to N/A. A checkless op is closed only
by an `attested` entry (a recorded `done` does not close it). Reasons are
cut to 200 chars and every identity value in them is masked. `status`
orders ops by `needs` and refuses (exit 2) a cycle or an unknown id.

<!-- fr:journal kind=decision scope=plan id=p1-op-kind-refusals created=2026-10-22T07:56:12+00:00 phase=1 -->
### p1-op-kind-refusals · decision · A record refuses `op` by a field validator; fr journal add refuses --kind op (phase 1)

`JournalItem.kind` keeps the `JournalKind` type and a validator refuses `op`
(the record kind is unchanged, as R17 says). `fr journal add --kind op` exits 2
naming `fr ops` before any write: the record-validation path would otherwise
surface a raw pydantic traceback.

<!-- fr:journal kind=discovery scope=plan id=p1-floor-above-installed-unparseable created=2026-10-22T07:56:12+00:00 phase=1 -->
### p1-floor-above-installed-unparseable · discovery · A plan floored at 5.28.0 is unparseable by the 5.27.0rc3 in this tree (phase 1)

fr.parser refuses a plan whose fr_version floor is above the installed fr, so
no plan in this repo can carry ops with the required `>=5.28.0` floor until
5.28.0 (or an rc of it) is installed. The self-review floor test patches the
parsed meta instead of writing `_meta.yaml`. Phases 2-4 that dogfood ops on
a real plan in this repo hit the same wall.

<!-- fr:journal kind=discovery scope=plan id=p1-runbook-shape-not-captured created=2026-10-22T07:56:12+00:00 phase=1 -->
### p1-runbook-shape-not-captured · discovery · frank's manual-operations.yaml shape was not captured (phase 1)

frank's checkout is outside this workspace and the isolation guard refuses
reading it, so the runbook reader accepts a top-level list of operations or a
mapping holding `ops:` or `operations:`, each item through `LegacyOp`. Capture
a real frank runbook (redacted) as a fixture before the frank follow-up relies
on it.

<!-- fr:journal kind=discovery scope=plan id=p1-op-entries-untagged-in-handoffs created=2026-10-22T07:56:12+00:00 phase=1 -->
### p1-op-entries-untagged-in-handoffs · discovery · record_op writes plan-scope op entries with no phase (phase 1)

An untagged plan-scope entry renders in full in every phase handoff. Phase 2's
apply/attest will write many of these; either tag them (`phase` on the entry)
or have compose_handoff collapse `op` entries.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-10-22T07:56:12+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a stub group and one registration line; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-10-22T08:41:35+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · OPS_FR_FLOOR=5.28.0 named the wrong release (phase 1)

release.py targets last final 5.26.0 + minor = 5.27.0, and rc1-rc3 exist without fr ops; a 5.28.0 floor made the shipping release refuse every ops plan, and >=5.27.0 would admit rc1-rc3 via version_floor.admits.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-10-22T08:41:35+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · status --phase refused a post-merge op needing a pre-merge op (phase 1)

`known` was set only for an id selection, so a cross-phase need read as unknown (exit 2).

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-10-22T08:41:35+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · The runbook reader rejected frank's real runbook (phase 1)

The real runbook is an `operations:` mapping with keys note/notes/done_note/decommissioned, non-string commands items, and statuses decommissioned/n/a/deferred/free text.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-10-22T08:41:35+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · Secret masking was whole-value substring replacement (phase 1)

Multi-line secrets, encoded forms and response bodies leaked into reason lines (R5).

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-10-22T08:41:35+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · Repo-authored probes ran with the operator's full environment and no trust step (phase 1)

Probes and identity `from:` commands got os.environ; a PR author could plant an exfiltrating probe. A spec gap (now R19) plus a code gap. Three follow-up automated security reviews hardened the trust design: (a) a trust record in a tracked journal is forgeable from a checkout; (b) the fingerprint must cover probe-affecting config and files a probe names; (c, d) it must cover indirect dependencies, via the whole committed tree minus only fr's own evidence files, never a prefix.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-10-22T08:41:35+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Probes had no timeout and inherited stdin (phase 1)

A prompting or blocking probe hung status.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-10-22T08:41:35+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · op entries rendered in full in every phase handoff (phase 1)

record_op writes phase=None, and compose_handoff renders untagged non-findings in full.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-10-22T08:41:35+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · Identities were re-resolved per op (phase 1)

Secret-reading `from:` commands re-ran for each op x identity.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-10-22T08:41:35+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · The date-pin fix raced at midnight (phase 1)

_today() read the clock after the pass.

<!-- fr:journal kind=discovery scope=plan id=p1-main-red-date-pin created=2026-10-22T08:41:35+00:00 phase=1 -->
### p1-main-red-date-pin · discovery · main has been red since 2026-10-19 on a date-pinned triage test (phase 1)

tests/unit/test_triage_driver_adapter.py pinned closeout-2026-10-14-1 while the driver names the collected close-out from the pass clock. It blocked this run's tests: ci gate, so the fix rides in this PR (commit fbac5f14, hardened by p1-r9).

<!-- fr:journal kind=review scope=plan id=p1-review-1 created=2026-10-22T08:41:35+00:00 phase=1 -->
### p1-review-1 · review · Phase 1 review: fr ops read model (phase 1)

Dispatched reviewer (separate context, opus) over bc878999..HEAD against spec R1-R3, R5, R7, R9, R17. 9 findings, all in scope, all fixed by the phase executor with tests (p1-r1..p1-r9); none refuted. Four automated commit-security reviews fed p1-r5's trust design (spec R19). Verified: 527/527 targeted tests pass; ruff, mypy, `fr validate artifacts` and `fr plan self-review` are clean.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-10-22T08:41:35+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: OPS_FR_FLOOR=5.28.0 named the wrong release (phase 1)

Floor is 5.27.0rc4; the check uses version_floor.admits, so >=5.27.0 is refused. Tests: test_the_ops_floor_is_the_predicted_release, test_the_ops_floor_is_above_every_cut_release (tag guard), test_the_ops_floor_admits_only_fr_ops_releases, test_self_review_refuses_a_floor_that_admits_an_earlier_rc.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-10-22T08:41:35+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: status --phase refused a post-merge op needing a pre-merge op (phase 1)

known = every loaded op id whenever a filter narrows the selection. Test: test_status_phase_filter_keeps_a_need_on_an_op_of_the_other_phase.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-10-22T08:41:35+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: The runbook reader rejected frank's real runbook (phase 1)

LegacyOp keeps unknown keys as prose with a warning, stringifies non-string items, maps done/done... to DONE (legacy) and decommissioned/n/a to N/A (legacy); Op stays strict; new fixture runbook-frank/ (example.com, 192.0.2.x). Tests: test_legacy_status_maps_per_r2, test_frank_runbook_shape_is_read_without_refusal, test_self_review_tolerates_frank_keys_in_step_blocks and others.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-10-22T08:41:35+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: Secret masking was whole-value substring replacement (phase 1)

fr/ops/mask.py masks each value, its lines and 6+-char tokens in raw, base64, urlsafe-base64 and URL-encoded forms, and decoded base64 runs; a body-like reason under an identity becomes `exit N`. Tests: test_a_secret_line_echoed_alone_is_masked, test_a_base64_echo_of_the_secret_is_masked, test_a_url_encoded_secret_is_masked, test_a_token_of_a_secret_is_masked, test_a_body_like_line_as_an_identity_reports_only_the_exit.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-10-22T08:41:35+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: Repo-authored probes ran with the operator's full environment and no trust step (phase 1)

fr/ops/probe.py runs every probe with a minimal env plus env_passthrough plus (check only) identity vars; `fr ops trust` stores grants per operator outside the repo (FR_OPS_TRUST_DIR > XDG_STATE_HOME > ~/.local/state, 0600, atomic), and the journal decision is audit only. The fingerprint covers the ops, .fr/ops.yaml settings, files named by probes, and the whole committed tree minus TRUST_EXCLUDED (journals, runs, matrix and its reports). Dirty fingerprinted paths refuse. The 'read-only' wording is gone. Tests: test_status_refuses_an_untrusted_set_and_runs_no_probe, test_a_committed_journal_decision_grants_nothing, test_a_new_script_under_docs_superpowers_invalidates_trust, test_frs_evidence_files_do_not_invalidate_trust, test_a_dirty_non_excluded_file_refuses, test_a_probe_gets_only_the_minimal_env and others. Spec R19 amended; P2's scaffold step mounts the store read-only.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-10-22T08:41:35+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Probes had no timeout and inherited stdin (phase 1)

stdin=DEVNULL plus a timeout (timeout_seconds, default 60); a timeout reads CANNOT-VERIFY 'timed out'. Tests: test_stdin_is_closed, test_a_probe_that_hangs_times_out, test_a_timed_out_check_is_cannot_verify, test_a_reference_that_hangs_times_out.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-10-22T08:41:35+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: op entries rendered in full in every phase handoff (phase 1)

compose_handoff collapses op entries and op-trust decisions to one line. Test: test_a_handoff_collapses_op_and_op_trust_entries.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-10-22T08:41:35+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: Identities were re-resolved per op (phase 1)

Memoised per invocation. Test: test_resolution_is_memoised_per_invocation.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-10-22T08:41:35+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: The date-pin fix raced at midnight (phase 1)

Both tests monkeypatch triage_batch_cmd._now to a fixed instant and assert closeout-2026-10-22-1 (verified that a 2027 instant fails them).

<!-- fr:journal kind=discovery scope=plan id=p2-trust-exclusion-narrowed created=2026-10-22T09:39:30+00:00 phase=2 -->
### p2-trust-exclusion-narrowed · discovery · Trust exclusion narrowed to exact file shapes (phase 2)

TRUST_EXCLUDED was prefix-based (runs/**, journals/**/*.md). is_trust_excluded now matches only journals/<specs|plans|debug>/<slug>.md, runs/<run-id>.yaml, runs/<run-id>.records/*.yaml and pr-body.md, and the four acceptance files, and never an entry whose git mode is 120000 or 100755. head_tree uses the ls-tree mode; dirty_paths uses the on-disk lstat mode. Committed as its own fix(ops) commit.

<!-- fr:journal kind=discovery scope=plan id=p2-seal-symlink-refused created=2026-10-22T09:39:30+00:00 phase=2 -->
### p2-seal-symlink-refused · discovery · seal refuses symlinks and targets outside the repo (phase 2)

seal lstat-walks the target and every parent below the repo root and refuses a symlink, refuses a lexically or really outside target (including ..), before any temp file is created. Tests: symlinked target, symlinked parent dir, absolute outside path, dotdot escape; the scenario plants a symlink too.

<!-- fr:journal kind=discovery scope=plan id=p2-trust-hashes-referenced-files created=2026-10-22T09:39:30+00:00 phase=2 -->
### p2-trust-hashes-referenced-files · discovery · A probe naming an in-repo file hashes it, so creating it by apply untrusts the set (phase 2)

referenced_files hashes any regular in-repo file a probe token names. A check like test -f made-x passes once apply creates that file, and the new file then reads as added and untrusts the op set. Fixtures and scenarios therefore keep marker files outside the repo (via env_passthrough variables); real ops that create in-repo files they also probe by path will need the same shape.

<!-- fr:journal kind=decision scope=plan id=p2-interactive-apply-path created=2026-10-22T09:39:30+00:00 phase=2 -->
### p2-interactive-apply-path · decision · Interactive apply runs on the operator's /dev/tty via probe.run_interactive (phase 2)

An interactive: true op needs a terminal (refused otherwise, even with --yes). It runs with stdin, stdout and stderr attached to /dev/tty (not this process's streams), no timeout, the minimal env, and its output is not captured so it cannot be masked. Tested with a pty. Non-interactive applies use run_probe (closed stdin, bounded at 10x the probe timeout, masked output). Confirmation: --yes covers non-mutating, --yes-mutating mutating; else the terminal prompt; else a refusal (exit 2) naming the flag.

<!-- fr:journal kind=decision scope=plan id=p2-scenario-trust-seam created=2026-10-22T09:39:30+00:00 phase=2 -->
### p2-scenario-trust-seam · decision · Scenarios grant trust through fr.ops.trust.grant_trust (phase 2)

fr ops trust is refused without a terminal by design, so the scenarios seed FR_OPS_TRUST_DIR with a helper that runs the candidate's own python and calls fingerprint/grant_trust (no cleaner seam exists). The ops profile is a fixture fr-profiles.yaml with ops: true plus FR_PROFILE and KUBERNETES_SERVICE_HOST.

<!-- fr:journal kind=discovery scope=plan id=p2-container-evidence-shared created=2026-10-22T09:39:30+00:00 phase=2 -->
### p2-container-evidence-shared · discovery · in_ops_profile reuses fr.isolation.where.container_evidence (phase 2)

Three copies of the container-evidence test exist (where.py, external.py, run/workspace.py). profile.py reuses where.container_evidence (injectable); the other two copies were left alone to keep this phase's blast radius small.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-10-22T09:39:30+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

attest reuses engine.status and the apply module's Prompt/Record ports; nothing duplicated to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-10-22T09:39:30+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

scenarios are new files sharing _common.sh; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · `fr ops apply <unknown-id>` exited 0 (phase 2)

_select/_closure dropped unknown ids; a typo read as success.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · A refusal mid-run hid ops already applied (phase 2)

ApplyRefused printed only the refusal after earlier ops had changed the target and been journaled.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · An apply-only op was re-applied every run and recorded `done` (phase 2)

Status never honoured that `done`; phase 3's PR body and gate fold would have counted it, sidestepping attestation.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · A second signal during cleanup aborted it (phase 2)

The handler stayed installed while cleanups ran; SIGHUP was unhandled.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · secret/clip --from ignored env_passthrough and timeout (phase 2)

read_value did not pass .fr/ops.yaml settings, unlike identity from:.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · --yes-mutating alone confirmed a mutating op (phase 2)

R4 says mutating ops also need --yes-mutating.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · Needs outside the selection were neither applied nor checked (phase 2)

A dependant ran without confirming an other-phase or runbook need.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · A multi-line attest --note crashed after confirmation (phase 2)

op_body raised ValueError after the prompt.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · seal with a missing target parent raised a traceback (phase 2)

mkstemp raised FileNotFoundError.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r10 · finding [open] (reviewer: in scope) · scaffold --ops baked an absolute host path into a committed devcontainer.json (phase 2)

It leaked the operator's username.

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r11 · finding [open] (reviewer: in scope) · A re-scaffold without --ops left the two files disagreeing (phase 2)

ops: true was kept while FR_PROFILE and the mount were dropped.

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r12 · finding [open] (reviewer: in scope) · The refusal route's exec line could not resolve a plan (phase 2)

No run matches chore/ops-<slug>.

<!-- fr:journal kind=finding scope=plan id=p2-r13 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r13 · finding [open] (reviewer: in scope) · A failed apply lost its stderr (phase 2)

The reason was the last stdout line only.

<!-- fr:journal kind=finding scope=plan id=p2-r14 created=2026-10-22T09:58:43+00:00 phase=2 state=open review_scope=in -->
### p2-r14 · finding [open] (reviewer: in scope) · The scenarios missed three cases (phase 2)

There was no apply-time identity failure, mutating refusal or no-check apply case.

<!-- fr:journal kind=discovery scope=plan id=p2-red-first-caveat created=2026-10-22T09:58:43+00:00 phase=2 -->
### p2-red-first-caveat · discovery · Review fixes were written before their tests (phase 2)

The executor wrote the p2-r1..r14 fixes, then stashed the source and re-ran the new tests: 11 failed and the apply module failed to import. That shows the tests detect the defects, but r2, r3, r6, r7 and r13 were not shown red individually. Recorded rather than glossed.

<!-- fr:journal kind=review scope=plan id=p2-review-1 created=2026-10-22T09:58:43+00:00 phase=2 -->
### p2-review-1 · review · Phase 2 review: apply, attest, profile, helpers (phase 2)

Dispatched reviewer (separate context, opus) over 2baae4ae..HEAD against R4, R6, R8, R10, R11 and R19. It reproduced p2-r1..r3 against the CLI with a throwaway probe test outside the repo. 14 findings, all in scope, all fixed with tests; none refuted. Mid-phase security fixes (trust exclusion narrowed to exact shapes, seal symlink refusal) were reviewed and judged sound. Verified: 913 targeted tests pass, scenarios pass, ruff/mypy/validate/self-review/acceptance check clean.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: `fr ops apply <unknown-id>` exited 0 (phase 2)

Apply and attest refuse (exit 2) naming each unknown id, hinting --runbook for a runbook-only id. Tests: test_p2_r1_an_unknown_op_is_refused_naming_it, test_p2_r1_a_runbook_only_op_says_runbook.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: A refusal mid-run hid ops already applied (phase 2)

ApplyRefused carries the partial result, which the CLI prints; a pre-flight refuses before the first apply when any remaining op would. Tests: test_p2_r2_a_refusal_after_work_carries_what_already_ran, test_p2_r2_preflight_refuses_before_the_first_apply, test_p2_r2_the_cli_prints_what_ran_before_a_refusal.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: An apply-only op was re-applied every run and recorded `done` (phase 2)

Records `result: open` (applied; no check — attest it), reports needs-attestation, and does not re-apply silently. Tests: test_p2_r3_an_apply_without_a_check_is_flagged_not_recorded_done, test_p2_r3_a_rerun_does_not_silently_reapply, plus a scenario case.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: A second signal during cleanup aborted it (phase 2)

Cleanup runs with SIGINT/SIGTERM/SIGHUP ignored; clean exits 130/143/129. Tests: test_p2_r4_a_second_signal_during_cleanup_does_not_abort_it, test_p2_r4_sighup_is_handled_like_the_others.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: secret/clip --from ignored env_passthrough and timeout (phase 2)

Both are passed. Test: test_p2_r5_from_honours_passthrough_and_timeout.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: --yes-mutating alone confirmed a mutating op (phase 2)

Both flags required. Test: test_p2_r6_yes_mutating_alone_does_not_confirm_a_mutating_op, plus a scenario case.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: Needs outside the selection were neither applied nor checked (phase 2)

Out-of-selection needs are status-checked before the first apply and must be DONE or N/A. Test: test_p2_r7_a_need_outside_the_selection_must_be_done.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: A multi-line attest --note crashed after confirmation (phase 2)

Refused before the prompt. Test: test_p2_r8_a_multiline_note_is_refused_before_the_prompt.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: seal with a missing target parent raised a traceback (phase 2)

Clean refusal; symlink state is re-checked before os.replace. Tests: test_p2_r9_a_missing_parent_dir_is_refused_cleanly, test_p2_r9_a_link_planted_while_the_command_runs_is_refused.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r10 -->
### p2-r10-resolved · finding [fixed] · resolves p2-r10: scaffold --ops baked an absolute host path into a committed devcontainer.json (phase 2)

The mount source uses ${localEnv:...} forms only. Test: test_p2_r10_the_mount_source_is_never_a_literal_host_path.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r11 -->
### p2-r11-resolved · finding [fixed] · resolves p2-r11: A re-scaffold without --ops left the two files disagreeing (phase 2)

An existing ops profile keeps its shape, with a note; --no-ops removes it. Tests: test_p2_r11_rescaffold_without_ops_keeps_the_ops_shape, test_p2_r11_no_ops_removes_the_key_and_the_shape.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r12 -->
### p2-r12-resolved · finding [fixed] · resolves p2-r12: The refusal route's exec line could not resolve a plan (phase 2)

The route names --plan when the slug is known. Test: test_p2_r12_the_route_names_the_plan_when_known.

<!-- fr:journal kind=finding scope=plan id=p2-r13-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r13 -->
### p2-r13-resolved · finding [fixed] · resolves p2-r13: A failed apply lost its stderr (phase 2)

Falls back to stderr's last line, masked. Test: test_p2_r13_the_applier_falls_back_to_stderr.

<!-- fr:journal kind=finding scope=plan id=p2-r14-resolved created=2026-10-22T09:58:43+00:00 phase=2 state=fixed resolves=p2-r14 -->
### p2-r14-resolved · finding [fixed] · resolves p2-r14: The scenarios missed three cases (phase 2)

fr-ops-status-apply.sh covers all three, plus an unknown op id.

<!-- fr:journal kind=discovery scope=plan id=p3-journal-reason-sanitised created=2026-10-22T10:58:05+00:00 phase=3 -->
### p3-journal-reason-sanitised · discovery · Every printed or recorded op reason goes through one sanitiser (phase 3)

Coordinator-requested security fix (review of phase 2's apply). fr.ops.mask.sanitise_reason
masks identity values AND env_passthrough values (the same mask rules) and drops a
body-looking line (JSON, or over 200 chars) whoever the probe ran as, stderr-derived
reasons included. status, apply and attest call it; record_op calls it again with the
repo's own env_passthrough values, so no write path can record an unsanitised reason
(a dropped one is recorded as "reason withheld: it looked like a response body").
Passthrough values under 6 characters are not treated as secrets (`DEBUG=1` would
otherwise mask every `1`). A reason with a long `disables:` suffix can now exceed 200
characters and is recorded as withheld; the live status line still shows it.

<!-- fr:journal kind=decision scope=plan id=p3-plan-has-ops-fail-closed created=2026-10-22T10:58:05+00:00 phase=3 -->
### p3-plan-has-ops-fail-closed · decision · plan_has_ops counts an unreadable ops carrier as ops, and finds an archived plan (phase 3)

The R13 promotion reads fr.ops.load.plan_has_ops over the run's emitted plan, falling back
to docs/superpowers/implemented/plans/<name> once archived. An ops.yaml or step block that
fails to load counts as ops, so a broken carrier holds the run behind devops rather than
silently dropping the gate. Exit gains ops_promoted for callers that want to say why.

<!-- fr:journal kind=decision scope=plan id=p3-merge-hold-as-unapproved created=2026-10-22T10:58:05+00:00 phase=3 -->
### p3-merge-hold-as-unapproved · decision · The pre-merge devops hold reports as an `unapproved` attempt with a reason (phase 3)

batch_merge.pre_merge_hold runs first in _approved_and_ready and returns
MergeAttempt("unapproved", reason="is held by gate:devops until gate:devops-passed ...").
Both callers already print `held: PR #n <reason>` for unapproved, so no new
MergeReadiness literal (and no caller switch) was needed.

<!-- fr:journal kind=decision scope=plan id=p3-gate-pass-run-resolution created=2026-10-22T10:58:05+00:00 phase=3 -->
### p3-gate-pass-run-resolution · decision · fr gate pass --gate devops with no --run and no run on the head ref behaves as before (phase 3)

With --run, an unreadable run is refused. Without it, the one run whose branch is the PR's
head ref is folded; several are refused (pass --run); none prints "no run here names
branch ...; no op evidence folded" and passes as today, so a hand pass of a row-level
devops gate on a repo with no run still works. Tester and every other gate ignore --run.

<!-- fr:journal kind=finding scope=plan id=p3-na-not-recordable created=2026-10-22T10:58:05+00:00 phase=3 state=open review_scope=in -->
### p3-na-not-recordable · finding [open] (reviewer: in scope) · An op that is N/A by its na_if probe can never be recorded closed (phase 3)

R14's gate pass folds recorded evidence only, but no `op` entry result means N/A
(done|open|failed|attested|proof) and apply/status skip an N/A op without writing.
So a plan op whose na_if passes holds `fr gate pass --gate devops` forever (only a
legacy `status: n/a` closes one). Phase 4's `fr ops gate` must record an N/A outcome
(a new result value is a journal-body vocabulary change) or the spec must say N/A ops
are attested. Not decided here.

<!-- fr:journal kind=finding scope=plan id=p3-matrix-testplan-tags-wording created=2026-10-22T10:58:05+00:00 phase=3 state=open review_scope=in -->
### p3-matrix-testplan-tags-wording · finding [open] (reviewer: in scope) · Row fr-ops-testplan-tags says an unknown tag is refused; R12 says it stays text (phase 3)

The row's acceptance text reads "an unknown tag is refused naming the step", but R12
says any other leading bracket stays text, and the brief required exactly that. The
implementation follows the spec; the row's acceptance wording needs correcting (no
set-status flag edits it).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-10-22T10:58:05+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

Step gained one defaulted field and a five-line tag parser; effective_step_gate is a three-branch function. Nothing was duplicated to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-10-22T10:58:05+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

devops_blockers composes existing pieces (run_plan_dir, load_ops, the evidence fold, missing_outcomes, steps_gated); the run lookup is one helper in gate_cmd. Nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-10-22T10:58:05+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

_manual_operations reuses run_plan_dir, load_ops and recorded_state, the same fold gate pass reads. Nothing to clean.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-10-22T11:36:16+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · `fr gate pass --gate devops` failed open when no run resolved (phase 3)

With no matching run, an unreadable cursor, a repo-root fallback or an empty head ref, the pass went through; a hand pass from main before merge lifted the hold with every op unchecked.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-10-22T11:36:16+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · The triage driver passed gate:devops by walked rows without folding op evidence (phase 3)

_gate_actions passed any gate whose rows were all walked, and the ledger never promoted because EXIT_INPUTS omitted plans.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-10-22T11:36:16+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · The recorded-only fold never closed an op that was already DONE or N/A (phase 3)

Status writes nothing and apply skipped with 'nothing written', so gate pass refused forever. This includes the known p3-na-not-recordable.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-10-22T11:36:16+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · An owed devops Test Plan step let the gate pass (phase 3)

missing_outcomes counted `owed` as recorded.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-10-22T11:36:16+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · The PR body could embed an absolute local path (phase 3)

`Not available: {e}` carried the full ops.yaml path into a public PR body.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-10-22T11:36:16+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · gate pass could crash with a traceback (phase 3)

run_exit's SectionError/AcceptanceError escaped.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-10-22T11:36:16+00:00 phase=3 state=open review_scope=in -->
### p3-r7 · finding [open] (reviewer: in scope) · gate pass could not find an archived run (phase 3)

Only live cursors were read.

<!-- fr:journal kind=finding scope=plan id=p3-r8 created=2026-10-22T11:36:16+00:00 phase=3 state=open review_scope=in -->
### p3-r8 · finding [open] (reviewer: in scope) · attest refused notes starting with [ or { (phase 3)

The body heuristic was applied to operator-typed text.

<!-- fr:journal kind=finding scope=plan id=p3-r9 created=2026-10-22T11:36:16+00:00 phase=3 state=open review_scope=in -->
### p3-r9 · finding [open] (reviewer: in scope) · Planner and board were unaware of the devops pre-merge hold (phase 3)

The planner planned a merge every pass and the board showed the PR as ready.

<!-- fr:journal kind=review scope=plan id=p3-review-1 created=2026-10-22T11:36:16+00:00 phase=3 -->
### p3-review-1 · review · Phase 3 review: Test Plan tags, devops promotion, holds, PR body (phase 3)

Dispatched reviewer (separate context, opus) over 58fe6253..HEAD against R12-R14 and the sanitiser commit. Back-compat confirmed: untagged steps parse unchanged, a run with no ops has an identical Exit and labels, and old PR bodies get a refusal with the edit command. 9 findings, all in scope, all fixed with tests; none refuted. The known items (p3-na-not-recordable, the testplan-tags row wording) are closed by p3-r3 and a matrix text fix with regenerated reports. Spec R7/R13/R14 were amended. Red-first held for every new test except a scenario expected-line edit and two pre-existing apply tests, which went red only together with the new r3 tests. Verified: 4168 targeted tests pass; ruff, mypy, validate, self-review and acceptance check are clean.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: `fr gate pass --gate devops` failed open when no run resolved (phase 3)

Each of those cases now refuses (exit 2), naming --run; `--no-run-evidence` is the explicit escape and is recorded in the pass comment. Tests: test_p3_r1_no_matching_run_refuses_naming_run, test_p3_r1_an_empty_head_ref_refuses, test_p3_r1_an_unreadable_cursor_is_a_refusal_not_no_run, test_p3_r1_outside_a_checkout_refuses, test_p3_r1_no_run_evidence_passes_a_row_only_gate_and_says_so, test_p3_r1_no_run_evidence_is_refused_when_a_run_names_the_branch.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: The triage driver passed gate:devops by walked rows without folding op evidence (phase 3)

The ledger copies the run's plan dir and carries ops_promoted; the rows route skips an ops-promoted devops gate, while a devops gate with no ops passes by rows as before. Tests: test_p3_r2_the_ledger_reads_the_plan_and_says_whether_ops_promoted, test_p3_r2_a_devops_gate_ops_promoted_is_never_passed_by_walked_rows, test_p3_r2_a_devops_gate_with_no_ops_still_passes_by_walked_rows.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: The recorded-only fold never closed an op that was already DONE or N/A (phase 3)

Apply records one done/na entry for a skipped op whose latest entry does not close it, and a re-run writes nothing; a recorded `na` closes an op only while it carries na_if (spec R7). Tests: test_p3_r3_a_closure_is_recorded_once_then_nothing_is_written, test_p3_r3_an_na_closure_is_recorded_once, test_p3_r3_a_check_but_no_apply_op_done_by_hand_records_done_once, test_p3_r3_a_recorded_na_closes_an_op_only_while_it_carries_na_if.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: An owed devops Test Plan step let the gate pass (phase 3)

Devops steps close only on ran or n/a. Test: test_p3_r4_an_owed_devops_step_does_not_close.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: The PR body could embed an absolute local path (phase 3)

Paths are made repo-relative. Test: test_p3_r5_an_unreadable_ops_yaml_names_a_repo_relative_path.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: gate pass could crash with a traceback (phase 3)

They are refused with exit 2. Test: test_p3_r6_an_unreadable_section_is_a_refusal_not_a_traceback.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-r7 -->
### p3-r7-resolved · finding [fixed] · resolves p3-r7: gate pass could not find an archived run (phase 3)

Lookup falls back to IMPLEMENTED_RUNS_REL. Test: test_p3_r7_an_archived_run_is_found.

<!-- fr:journal kind=finding scope=plan id=p3-r8-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-r8 -->
### p3-r8-resolved · finding [fixed] · resolves p3-r8: attest refused notes starting with [ or { (phase 3)

Typed mode applies only the length rule, with an accurate message. Tests: test_p3_r8_a_note_may_start_with_a_bracket_or_brace, test_p3_r8_an_overlong_note_is_refused_with_the_length_rule.

<!-- fr:journal kind=finding scope=plan id=p3-r9-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-r9 -->
### p3-r9-resolved · finding [fixed] · resolves p3-r9: Planner and board were unaware of the devops pre-merge hold (phase 3)

One predicate (fr.labels.pre_merge_held) and one message serve merge, planner and board: a held action plus a needs-devops lane. Tests: test_p3_r9_the_planner_never_merges_a_pr_held_by_gate_devops, test_p3_r9_a_pr_held_by_gate_devops_is_awaiting_devops_on_the_board, test_p3_r9_a_passed_devops_gate_merges_as_before.

<!-- fr:journal kind=finding scope=plan id=p3-na-not-recordable-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-na-not-recordable -->
### p3-na-not-recordable-resolved · finding [fixed] · resolves p3-na-not-recordable: An op that is N/A by its na_if probe can never be recorded closed (phase 3)

Closed by p3-r3: the `na` result value, recorded once by apply.

<!-- fr:journal kind=finding scope=plan id=p3-matrix-testplan-tags-wording-resolved created=2026-10-22T11:36:16+00:00 phase=3 state=fixed resolves=p3-matrix-testplan-tags-wording -->
### p3-matrix-testplan-tags-wording-resolved · finding [fixed] · resolves p3-matrix-testplan-tags-wording: Row fr-ops-testplan-tags says an unknown tag is refused; R12 says it stays text (phase 3)

Row text now says any other leading bracket stays step text, matching R12; reports regenerated.

<!-- fr:journal kind=decision scope=plan id=p4-gate-ports created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-gate-ports · decision · The DevOps stage is a sequencer over host, workspace, forge, prompt and state ports (phase 4)

fr/ops/gate.py decides and runs nothing itself (STAGES is a table of number, name,
done-predicate, action). GateHost runs this fr in the base checkout (isolation
up/exec/verify-merge, fetch); OpsTree is the ops workspace (gitseam.Worktree git, and
this fr with the workspace as its checkout: trust, closeout outcome, gate pass,
archive); GateForge is the GhClient adapter; GatePrompt the operator's tty. Op stages
parse `fr ops status --json` via exec, skip ops the recorded evidence closes, confirm
the rest on the host and run `fr isolation exec ... fr ops apply <id> --plan <plan>
--yes [--yes-mutating]`, then require every op of the phase closed by recorded
evidence. Trust is (re-)checked on the host before every probing stage (1, 3, 4):
the stage-3 rebase moves the tree, so the grant must cover the merged revision.

<!-- fr:journal kind=decision scope=plan id=p4-status-ready created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-status-ready · decision · Stage 3's `ready:` check is a new `fr ops status --ready` (phase 4)

No CLI evaluated `ready:` alone (apply did, inline), so stage 3 runs
`fr ops status --phase post-merge --ready` through exec: each selected op's ready
probe, READY / NOT READY with its sanitised reason, exit 0 once every one passes.

<!-- fr:journal kind=decision scope=plan id=p4-stage5-owed created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-stage5-owed · decision · Stage 5 takes ran/na/owed per devops step; owed completes stage 5 and stage 6 refuses (phase 4)

The operator answers each devops Test Plan step `ran <evidence>`, `na <reason>` or
`owed <why>`, recorded through `fr closeout outcome`; a blank answer stops stage 5.
An owed step is recorded but (R14) does not close it, so stage 6's gate pass refuses:
that is the scenario's "stage-6 refusal while a [devops] step has no ran/n/a outcome".

<!-- fr:journal kind=discovery scope=plan id=p4-confirm-read-nothing created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-confirm-read-nothing · discovery · TtyPrompt.confirm read nothing back from a real terminal (phase 2 defect) (phase 4)

confirm opened the tty as a text "r+" stream and readline() after its own write
returned "" on a pty, so every terminal confirmation (apply without --yes, attest,
and the gate's merge) read as "no". Shown red with a pty test, fixed by one fd-level
line reader shared with the new `ask` (stage 5). Commit 9d3b1edf.

<!-- fr:journal kind=discovery scope=plan id=p4-isolated-python created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-isolated-python · discovery · Every `python -m fr` fr starts runs isolated (-I) (phase 4)

Coordinator security finding (HIGH). `[sys.executable, "-m", "fr"]` with a PR
checkout as cwd put the checkout first on sys.path, so a planted top-level `fr/`
package ran instead of fr, with the operator's credentials. All five call sites
(gitseam run_fr/run_this_fr, isolation gc, debt archive, the driver's re-exec) now
pass `-I`; editable/uv installs still resolve (site-packages .pth files are still
processed). Red first: a planted fr/__init__.py writing a marker is not imported, and a
tripwire test refuses a bare `-m fr`. Commit a4dcf0cb.

<!-- fr:journal kind=discovery scope=plan id=p4-merge-head-pinned created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-merge-head-pinned · discovery · Stage 2 merges only the head stage 1 verified (phase 4)

Coordinator security finding (MEDIUM). Stage 2 merged the LIVE head_oid, so a push
after stage 1 would merge an unverified head. Stage 1 now records the head it cut the
workspace from (and refuses a reused workspace not cut from the live head); stage 2
refuses (exit 2, nothing merged) when the live head differs, naming the way to redo
stage 1, and passes the RECORDED sha to pr_merge; stage 3 rebases from it.
Commit 6746fe11; where it is recorded moved in p4-gate-state-host-side.

<!-- fr:journal kind=discovery scope=plan id=p4-gate-state-host-side created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-gate-state-host-side · discovery · The DevOps stage's state lives host-side; journal decisions are audit only (phase 4)

Coordinator security finding (HIGH), R15 amended. The ops workspace is cut from the
PR, so its plan journal is PR-controlled: a PR could pre-commit gate-stage-1..5 to
skip the pre-merge ops or forge the verified head. Stage completion and the stage-1
head now live in HostGateState at $XDG_STATE_HOME/fr/ops-gate/<repo-key>/<run>.json
(FR_OPS_GATE_DIR overrides; trust's atomic 0600 writer and repo key); gate-stage-<n>
decisions are still written, never read. A recorded or forge sha must be 40/64 hex
(exit 2 otherwise); stage 3 refuses when the merged PR's head is not the recorded
one; rebase, merge-base and fetch put --end-of-options before every revision. Red
first: planted journal stages skip nothing, a planted head is ignored, `--exec=x` is
refused, the argv carries --end-of-options. Commit 03cacb40.

<!-- fr:journal kind=discovery scope=plan id=p4-red-first-caveat created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-red-first-caveat · discovery · The sequencer and its first tests were written together (P4.T1) (phase 4)

gate.py was drafted before test_ops_gate.py; it was moved aside and the new tests
run red (import error) before it was restored, so the suite was shown to need the
module but no individual test was shown red against a wrong implementation. Every
later test (the CLI, --ready, rebase_onto, ask/confirm, the DevOps brief, the three
security fixes) was written and shown red before its fix.

<!-- fr:journal kind=discovery scope=plan id=p4-scenario-in-process-forge created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-scenario-in-process-forge · discovery · The gate-stage scenario fakes the forge in process; every other fr is real (phase 4)

`fr ops gate` builds its forge client (and gate pass, archive and verify-merge build
theirs) in process, so the scenario's driver runs the candidate's python, swaps those
factories, the prompt and the interactivity seam, and routes the stage's host `fr`
calls in process; `fr isolation exec` and the `fr ops` it runs are real processes in a
host-worktree workspace. origin is a local bare repo at file://localhost/.../
derio-net/fixture.git; the fake merge moves its main. Passed locally against the
worktree's venv fr; CI runs it through tests/integration/test_scenarios.py.

<!-- fr:journal kind=discovery scope=plan id=p4-explainer-html-owed created=2026-10-22T12:47:31+00:00 phase=4 -->
### p4-explainer-html-owed · discovery · 01-fr-goal.html regeneration is owed to the orchestrator (phase 4)

docs/explainers/01-fr-goal.md gained two paragraphs (manual operations in §8, the
DevOps brief in §9); the renderer is not reachable from this sandbox, so the .html
was not regenerated and the published page is behind until it is.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-10-22T12:47:31+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

devops_brief/devops_gated are two short functions beside closeout_brief, chosen by one branch in pickup; nothing duplicated to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t3 created=2026-10-22T12:47:31+00:00 phase=4 -->
### no-refactor-p4-t3 · discovery · no-refactor-because P4.T3 (phase 4)

a new skill file plus one sentence and a listing entry; the mirrors are generated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t4 created=2026-10-22T12:47:31+00:00 phase=4 -->
### no-refactor-p4-t4 · discovery · no-refactor-because P4.T4 (phase 4)

docs and a new scenario script; the scenario's fake forge lives in its own driver, nothing shared to fold

<!-- fr:journal kind=discovery scope=plan id=p4-evidence-resolver-parity created=2026-10-22T13:21:02+00:00 phase=4 -->
### p4-evidence-resolver-parity · discovery · The PR-carried exclusion covers every journal location the readers resolve (phase 4)

Coordinator security finding (HIGH) on the p4-r2 fix. The head exclusion read only the live journal path, while the evidence readers fall back to the archived one (resolve_journal_read_path), so a PR could plant evidence in implemented/journals that was honoured but never excluded. journal_read_candidates is now the one list both use (live, then archived); a PR adding or changing files under docs/superpowers/implemented/journals is refused before anything comes up; an unparseable journal at the head is a refusal (exit 2), never an empty exclusion. Red first: archived-only planted evidence closes nothing; the archived-dir change and the malformed head journal are refused. Commit 698bbcf2.

<!-- fr:journal kind=discovery scope=plan id=p4-trusted-default-branch created=2026-10-22T13:21:06+00:00 phase=4 -->
### p4-trusted-default-branch · discovery · The DevOps stage takes the default branch from trusted sources only (phase 4)

Coordinator security finding (HIGH) on the p4-r1 fix. gate.default came from the PR's base_ref, so a PR opened against a side branch carrying a modified ops profile compared equal and the profile check passed. The default branch is now the forge's repo metadata (GhClient.default_branch) cross-checked with the base clone's origin/HEAD; either missing or a disagreement is refused (exit 2), and a PR whose base is not that branch is refused in stages 1 and 2. The profile comparison and the stage-3 rebase use it. Red first: side-branch base and forge/origin mismatch refused. Commit 698bbcf2.

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · Stage 1 built the ops container from the PR head's own devcontainer config before trust (phase 4)

A hostile PR's initializeCommand would run on the host, or its postCreateCommand with ops secrets, before any trust prompt (R19). A follow-up security review found the comparison base came from the PR's own base_ref.

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · Op closure and step outcomes were read from the PR-controlled journal (phase 4)

A PR could pre-commit done/attested entries or ran outcomes. A follow-up review found the head exclusion read only the live journal path while readers fall back to archived ones.

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · An owed stage-5 answer was unrecoverable (phase 4)

Stage 6 refused forever: closeout outcome refused a re-record, and resolutions were ignored.

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · Stage 8 archive filed nothing for out-of-scope findings (phase 4)

It was captured, with no --issues.

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · Workspace reuse accepted a descendant head (phase 4)

Stage 3's rebase would then carry unpinned PR commits.

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · Spec §I contradicted the amended R15 (phase 4)

§I still named the journal as the stage's state.

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · -I broke --user and PYTHONPATH installs (phase 4)

-I drops the user site and PYTHONPATH; only the cwd entry is the threat. A follow-up review found that empty or relative PYTHONPATH entries reopen the cwd hole under -P.

<!-- fr:journal kind=finding scope=plan id=p4-r8 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r8 · finding [open] (reviewer: in scope) · fr-goal's hand-off told the operator to merge in every mode (phase 4)

A devops run merged by hand would run pre-merge ops after the merge.

<!-- fr:journal kind=finding scope=plan id=p4-r9 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r9 · finding [open] (reviewer: in scope) · docs/ops.md omitted operator essentials (phase 4)

--profile/--method, the state path, recovery and which checkout to run from were missing.

<!-- fr:journal kind=finding scope=plan id=p4-r10 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r10 · finding [open] (reviewer: in scope) · Stage 3 misread a trust refusal as 'not ready' (phase 4)

Exit 2 was mapped to not-ready.

<!-- fr:journal kind=finding scope=plan id=p4-r11 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=in -->
### p4-r11 · finding [open] (reviewer: in scope) · A stage could be marked done with its record unpushed (phase 4)

Host state was marked before the commit and push. A follow-up security review found that the first fix (push before marking) pushed the unmerged PR head to a base-repo branch pre-merge, a pwn-request risk.

<!-- fr:journal kind=finding scope=plan id=p4-r12 created=2026-10-22T13:28:53+00:00 phase=4 state=open review_scope=out -->
### p4-r12 · finding [open] (reviewer: out of scope) · file_lock.py and fr_herdr managed.py spawn python -c 'import fcntl' with an inherited cwd (phase 4)

A planted fcntl.py in the cwd would be imported (no -I/-P). True, but this change does not touch either spawn; filed at deliver.

<!-- fr:journal kind=review scope=plan id=p4-review-1 created=2026-10-22T13:28:53+00:00 phase=4 -->
### p4-review-1 · review · Phase 4 review: DevOps stage, pickup, skill, docs (phase 4)

Dispatched reviewer (separate context, opus) over 92a8c76d..HEAD against R15, R16, R18 and the amended R7/R13/R14/R19. 12 findings: 11 in scope, all fixed with tests; 1 out of scope (p4-r12, filed at deliver). Six follow-up automated security reviews hardened the fixes (planted-module isolation, merge-head pinning, host-side stage state, trusted default branch, evidence-resolver parity, no push before merge); one corrected a regression introduced by the orchestrator's own p4-r11 instruction. Red-first held for every new test except test_the_ops_branch_push_is_leased and a guard that already passed. Verified: 1815 targeted tests pass, the scenario passes, ruff/mypy/validate/self-review/acceptance/parity clean.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: Stage 1 built the ops container from the PR head's own devcontainer config before trust (phase 4)

Stage 1 refuses before any isolation up when .devcontainer/<ops>/** or fr-profiles.yaml differ from the TRUSTED default branch, which is taken from forge repo metadata, cross-checked with origin/HEAD; a PR based elsewhere is refused. Tests: test_a_pr_modified_ops_profile_is_refused_before_anything_comes_up, test_a_reused_workspace_is_checked_too, test_a_pr_based_on_a_side_branch_is_refused, test_a_forge_and_origin_head_mismatch_is_refused, test_the_profile_comparison_uses_the_trusted_branch.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: Op closure and step outcomes were read from the PR-controlled journal (phase 4)

Checked ops close only by live status; attestations and outcomes count only when absent at the recorded head, resolved through journal_read_candidates (live and archived, shared with the readers). A head journal that fails to parse refuses, and a PR touching archived journals is refused. Docs corrected. Tests: test_pre_committed_done_entries_close_no_checked_op, test_the_merge_gate_reads_live_status_not_the_journal, test_a_pre_committed_attestation_closes_nothing, test_evidence_planted_in_the_archived_journal_closes_nothing, test_a_pr_touching_the_archived_journals_is_refused, test_a_malformed_journal_at_the_head_is_a_refusal.

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: An owed stage-5 answer was unrecoverable (phase 4)

One outcome fold: a later outcome supersedes owed, and an owed entry resolved fixed closes it; stage 6 names the recovery command. Tests: test_an_owed_step_then_a_ran_outcome_closes_it, test_an_owed_step_resolved_fixed_closes_it, test_stage_6_names_the_recovery_command_and_a_rerun_completes, test_closeout_outcome_supersedes_an_owed_step, plus the scenario.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: Stage 8 archive filed nothing for out-of-scope findings (phase 4)

It passes --issues from run_out_of_scope (shared with closeout_brief), or --no-issues. Tests: test_stage_8_archives_with_the_out_of_scope_ids, test_stage_8_files_nothing_without_a_tracker_or_findings.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: Workspace reuse accepted a descendant head (phase 4)

The cut sha is kept in host state and must equal the head. Tests: test_a_reused_workspace_not_cut_from_the_live_head_is_refused, test_a_reused_workspace_with_no_recorded_cut_is_refused.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: Spec §I contradicted the amended R15 (phase 4)

§I now says progress and the verified head live in host state (spec commit).

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: -I broke --user and PYTHONPATH installs (phase 4)

-P everywhere, through fr.safe_spawn (fr_argv, safe_fr_env), which keeps only absolute PYTHONPATH entries; _run gained exact_env and keeps two builders. Tests: test_every_python_m_fr_in_the_source_is_safe_path, test_a_relative_pythonpath_never_imports_a_planted_fr[: . lib a::b], test_safe_fr_env_keeps_only_absolute_pythonpath_entries, test_every_python_m_fr_spawn_goes_through_the_helper.

<!-- fr:journal kind=finding scope=plan id=p4-r8-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r8 -->
### p4-r8-resolved · finding [fixed] · resolves p4-r8: fr-goal's hand-off told the operator to merge in every mode (phase 4)

Qualified with the fr ops gate route (119 lines); both mirrors regenerated.

<!-- fr:journal kind=finding scope=plan id=p4-r9-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r9 -->
### p4-r9-resolved · finding [fixed] · resolves p4-r9: docs/ops.md omitted operator essentials (phase 4)

All added, plus a 'What the stage trusts' section.

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r10 -->
### p4-r10-resolved · finding [fixed] · resolves p4-r10: Stage 3 misread a trust refusal as 'not ready' (phase 4)

Exit 2 surfaces as a refusal. Test: test_a_ready_refusal_surfaces_as_a_refusal.

<!-- fr:journal kind=finding scope=plan id=p4-r11-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=fixed resolves=p4-r11 -->
### p4-r11-resolved · finding [fixed] · resolves p4-r11: A stage could be marked done with its record unpushed (phase 4)

Pre-merge stages commit locally only and nothing is pushed until stage 3 has rebased onto the trusted default; afterwards a stage is marked only after commit and push, each push --force-with-lease on the last pushed sha. Tests: test_a_failed_push_leaves_the_stage_not_done, test_nothing_is_pushed_before_the_merge_and_the_rebase, test_pushes_carry_a_lease_on_the_last_pushed_sha, test_the_ops_branch_push_is_leased.

<!-- fr:journal kind=finding scope=plan id=p4-r12-resolved created=2026-10-22T13:28:53+00:00 phase=4 state=open resolves=p4-r12 out_of_scope=true -->
### p4-r12-resolved · finding [out-of-scope] · resolves p4-r12: file_lock.py and fr_herdr managed.py spawn python -c 'import fcntl' with an inherited cwd (phase 4)

Neither spawn is touched by this change; both predate it. It is filed as its own issue at deliver.

<!-- fr:journal kind=finding scope=plan id=p4-r12-resolved-2 created=2026-10-22T13:30:52+00:00 phase=4 state=open resolves=p4-r12 tracked_by=https://github.com/derio-net/super-fr/issues/1230 -->
### p4-r12-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1230] · resolves p4-r12: file_lock.py and fr_herdr managed.py spawn python -c 'import fcntl' with an inherited cwd (phase 4)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1230.
