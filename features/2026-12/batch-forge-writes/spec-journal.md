<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-forge-writes

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-25T11:10:30+00:00 input=true -->
### operator-brief · discovery · Batch forge-writes: claims, locks and debt writes behave (6 issues, one PR)

Batch `forge-writes` of derio-net/super-fr: 6 issues, delivered as ONE pull request.
Batch title: Claims, locks and debt writes behave.

- super-fr#1862: the batch claim reads its forge policy through the forge while the driver
  reads the clone's. `claim_writes.quiet_block` always reads through `client_policy`;
  `WaveDriver.policy` reads the checkout's settings when it has one, so with an explicit
  `--checkout` the two can disagree on whether labels and comments may be written.
- super-fr#1863: a shared FR_TRIAGE_LOCK_DIR allows symlink planting, lock denial of service
  and forged holder text (default umask, no owner check, open follows symlinks).
- super-fr#1898: batch adopt's remote branch delete (and close/comment) on the product repo
  sits outside git.push/git.pr; only `--yes` guards them.
- super-fr#1851: other exact-login trust checks outside triage (debt issue, gate backfill);
  neither reads `pr_authors`, so a second host running as another forge user does not
  recognise the first one's debt issue or backfill comments.
- super-fr#1852: camelCase token parameters (refreshToken=, apiToken:) are not masked.
- super-fr#1853: BOT_LOGINS keeps a bare github-actions, so the account-type check never
  constrains the debt bot. Every reader must be checked before the bare entry goes.

Owns triage/claim_writes.py, batch_adopt.py, operation_lock.py, file_lock.py, debt/render.py
and debt_cmd.py. Confirm each defect on main first; one that is gone gets evidence, not code.
Fix small findings in this PR instead of filing them. Ask the operator only for a real
product decision, in one round. pytest -n 2 at most in the container, one run at a time; CI
is the suite evidence. New sessions on Opus only. Leave the PR draft; never approve or merge.

<!-- fr:journal kind=discovery scope=spec id=defects-confirmed created=2026-12-25T11:10:30+00:00 -->
### defects-confirmed · discovery · All six defects are in the code at v11.7.2; the adopt one is unreachable in a real run

#1862 claim_writes.py:54-65 against wave_driver_reach.py:249-267. #1863 file_lock.py:32-33
and operation_lock.py:117. #1851 debt_cmd.py:295-319 and gatebackfill/apply.py:168-169 (and
trackers.adopt_states, adopt_discharged, archive_followups.is_owned_issue). #1852
debt/render.py:57-60. #1853 debt/render.py:22, read by debt_cmd, acceptance_cmd,
triage/debt.py and triage/intake.py. #1898 batch_adopt.py:348-365 against :398-420; but
`_rename_gate` refuses every rename under quiet and stealth and `_placement_gate` refuses
`repo`, so the close and the delete run only once that rename is built.

<!-- fr:journal kind=decision scope=spec id=trust-reach created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### trust-reach · decision · pr_authors reach the debt issue and the gate backfill, its trackers and closes included

Round 1, question 1 (#1851). Not fr archive or fr journal resolve, which share the owed-issue
check; and not recognition alone. If pr_authors cannot be read, fr says so and trusts only
today's accounts. decider: operator.

<!-- fr:journal kind=decision scope=spec id=lock-directory created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### lock-directory · decision · A lock directory the user owns is tightened; one another user owns is refused

Round 1, question 2 (#1863). Hosts with umask 002 keep working. Not refusing both, and not a
warning. In every option the file is opened without links, is the user's own regular file and
is private. decider: operator.

<!-- fr:journal kind=decision scope=spec id=adopt-gate created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### adopt-gate · decision · Adopt's branch delete asks under git.push and its PR close under git.pr

Round 1, question 3 (#1898). In the one existing question. The unreachable supersede path is
kept, not removed. decider: operator.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### verification · decision · Unit tests for each requirement in CI verify this run; no walk, no post-merge row

Round 1, question 4. Every row is `none` with that reason; no Test Plan. decider: operator.

<!-- fr:journal kind=decision scope=spec id=light-shape created=2026-12-25T11:10:30+00:00 decided_by=operator -->
### light-shape · decision · The run uses fr-goal-light: the six fixes are one agentic phase

Told to the operator with the question round. Six small fixes in one area, one PR.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-25T11:10:30+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Four of the six fixes decide whom fr trusts or which file it opens before it writes

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-25T11:25:39+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The move lock in state_home._move_lock is an exclusive_file_lock caller that the spec and plan both miss

check: codebase
target: spec
evidence: packages/fr/src/fr/triage/state_home.py:288-318 (`_move_lock`: `with exclusive_file_lock(path)`, `except FileLockError` -> `TriageError(f"cannot take {path}: {exc}")`, no `except OSError`); path from state_home.py:250-251 (`_lock_root() / f"move-{cache.name}.lock"`, under FR_TRIAGE_LOCK_DIR); spec Design §Locks names only `replacement_scope_lock`, `hold_shared`, the state lock and the capacity ledger; plan P1.T3.S2 tests only those.
scope: this change opens the shared lock differently (O_NOFOLLOW, O_NONBLOCK, ownership refusals), and this caller of the changed helper is left unhandled.
A move-lock refusal gives "cannot take <path>: ..." and does not name FR_TRIAGE_LOCK_DIR, which R3 requires for the triage locks. The new open fails with errno ELOOP on a link and ENXIO on a FIFO opened write-only and non-blocking. If those come out as a bare `OSError` and not as `FileLockUnsafe`, `_move_lock` lets them through as a traceback, which R3 forbids. Fix: say in the Design that `open_lock_file` turns every refusal (ELOOP, ENXIO, EISDIR, not a regular file, another user's) into `FileLockUnsafe`. Name `_move_lock` among the callers that wrap it in their own error with FR_TRIAGE_LOCK_DIR. Add a `_move_lock` case to P1.T3.S2.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-25T11:25:39+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · An empty FR_TRIAGE_LOCK_DIR makes the operation locks use the current directory, which R3 would now tighten

check: codebase
target: spec
evidence: packages/fr/src/fr/triage/operation_lock.py:43-44 (`Path(os.environ.get("FR_TRIAGE_LOCK_DIR", default))`: an empty value gives `Path("")`, the current directory) against packages/fr/src/fr/triage/state_home.py:244-247 (`os.environ.get(...) or default`).
scope: the two roots already disagree, but only this change adds a chmod of whatever directory the root resolves to.
With `FR_TRIAGE_LOCK_DIR=` set but empty (an unset CI variable, say), the scope and state-write locks land in the current directory, often the product checkout. Under R3, fr would then remove group and other write from that directory and create lock files in it. The move lock would go to the default directory meanwhile. Fix: use one `_lock_root` with the `or` rule for both modules, so empty means the default, and add a test that an empty value never touches the current directory.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-25T11:25:39+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The lock-file check accepts a hard link to another file of the user's, and the spec's Design leaves out the non-blocking open

check: consistency
target: spec
evidence: spec R2 ("only when it is a regular file owned by the user running fr ... a looser one of the user's own is made private"); spec Design §Locks ("opens the file with O_NOFOLLOW and mode 0600, and judges the open descriptor with fstat"); plan P1.T3.S3 adds O_NONBLOCK, which the spec does not mention; R3's refusal message covers only a directory another user owns.
scope: the new open-and-judge rule is this change's own design.
`fstat` owner and regular-file checks pass for a hard link that another user planted while the directory was still group-writable, i.e. before this change tightens it. macOS has no protected_hardlinks. fr would then fchmod the linked file (one of the user's own files) to 0600 and flock it. Fix: refuse when `st_nlink != 1`. Have a refused entry inside a directory the user owns (link, FIFO, another user's file, extra hard link) name the file and say to remove it; "use a directory you own" is the wrong advice there. Also put the non-blocking open (the FIFO denial of service in #1863) into the spec's Design, so spec and plan agree on what defends the FIFO case.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-25T11:25:39+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The claim policy for batch cancel is undefined when the batch never dispatched, and the plan has no cancel test

check: consistency
target: spec
evidence: packages/fr/src/fr/commands/triage_batch_cmd.py:866 (`env = claim_env(target, facts)`), :881-884 (`if dispatched: _tracking_gate(checkout_path, owner_repo, yes=yes)`; "a batch that never dispatched ... takes no tracking gate and needs no clone"), and the release writes that follow while `touches_forge`; spec Design §Claims ("`batch cancel` uses its checkout's policy, the one its tracking gate read"); `_tracking_gate` (triage_batch_cmd.py:1051-1053) returns nothing; plan P1.T4.S1 tests claim writers, the driver and dispatch only.
scope: R1's rule for cancel is new in this spec, and it is incomplete.
A cancel of a never-dispatched batch that still releases claims (wave set, or claimed) opens no checkout, so "the one its tracking gate read" does not exist there. Fix: state that a dispatched cancel uses its checkout's `local_policy`, with an unreadable one given as its reason, and that an undispatched cancel reads the policy through the forge, per R1's no-checkout rule. Add both cases to P1.T4.S1. triage_batch_cmd.py is two lines under its budget (plan prose), so say in P1.T4.S2 that the policy is built in claim_sync and the command only passes the checkout path.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-25T11:25:39+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · Reusing the epic reader unchanged would let a forge read failure abort `fr debt issue`, contrary to R8

check: codebase
target: spec
evidence: packages/fr/src/fr/epic/guards.py:59-83 (`_run_config` catches only SettingsError, TriageError, yaml.YAMLError, ValidationError, and raises ConfigError "... for epic author trust"); packages/fr/src/fr/triage/collect.py:1401-1437 (`read_config_lenient`: "Any other forge failure propagates"); the epic caller survives because admission_refusal catches `_READ_ERRORS`; packages/fr/src/fr/commands/debt_cmd.py:276-278 (`except FORGE_ERRORS` -> exit 1).
scope: `trusted_accounts` is new here, and R8 requires that a failed read degrade to today's trust.
If `trusted_accounts` reuses `reviewed_config` and catches only ConfigError, a rate limit, a 5xx or a 403 on fr-config ends `fr debt issue` with "the forge refused" (exit 1). The gate backfill would likewise fail where R8 asks for one line and today's accounts. Fix: have `trusted_accounts` also catch the forge errors (FORGE_ERRORS) into its line, and give `reviewed_config` an error text that no longer says "epic author trust". In P1.T6.S1, test a forge error as well as invalid configuration.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-25T11:25:39+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The Design shape leaves out modules that the Design text changes

check: consistency
target: spec
evidence: Design §Trust ("The driver passes the pr_authors it collected"): packages/fr/src/fr/triage/wave_driver_execute.py:806 (`close_gate_trackers(...)` in `_pass_gate`). Design §Claims (batch cancel): packages/fr/src/fr/commands/triage_batch_cmd.py:866. "fr journal resolve ... pass the viewer alone": packages/fr/src/fr/commands/journal_cmd.py:952-959. `_claim_plan` must call `self.policy`, but SnapshotMixin (wave_driver_snapshot.py:105) is typed by DriverState (packages/fr/src/fr/triage/wave_driver_ports.py:127), which declares `forge_off` (:392) and no `policy`.
scope: the picture is a claim about this change, and it draws less than the Design does.
The shape lists none of wave_driver_execute.py, triage_batch_cmd.py, journal_cmd.py or wave_driver_ports.py. Fix: add each with a one-line note: the gate pass passes the trusted logins; cancel's policy; the viewer as the trusted set; DriverState declares `policy`.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-25T11:25:39+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The plan's trust tests leave out R8 for the backfill and the driver's gate pass, and name files that do not exist

target: plan
check: plan
evidence: P1.T6.S1 tests R8's unreadable configuration only for `fr debt issue`. P1.T6.S3 covers the gatebackfill modules and test_gate_close_trackers.py, but not the driver route (wave_driver_execute.py:761-815) or an unreadable configuration on the backfill or gate-pass routes. P1.T6.S1 says "test_epic guards tests", but no such file exists; the callers of `fr.epic.guards` are tested in tests/unit/test_epic_publish.py:599, test_migration_run_issue.py:131, test_real_glabclient.py:76 and test_real_teaclient.py:51. P1.T6.S3's archive and journal exclusion names no test file.
scope: R7 and R8 each name these routes, so missing tests leave this change's requirements unproven.
Fix: in P1.T6.S3, (a) add a driver gate-pass test where another `pr_authors` login's tracker closes using the collected `pr_authors`; (b) add an unreadable-configuration case for `fr gate backfill` and `fr gate pass` (one line, viewer only); (c) name the four epic test files and the archive and journal test files the exclusion goes in.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-25T11:25:39+00:00 -->
### spec-plan-review-1 · review · independent spec and plan review: 7 findings (s1-s7)

findings: s1 move lock not covered; s2 empty FR_TRIAGE_LOCK_DIR resolves to the current directory; s3 hard-link check and the non-blocking open missing from the Design; s4 cancel policy undefined when undispatched; s5 a forge failure in trusted_accounts; s6 Design shape incomplete; s7 plan trust-test gaps (target: plan).
decisions: trust-reach (R6-R8, closes included, archive and journal excluded), lock-directory (R3 tighten or refuse; R2 no links, own regular file, private), adopt-gate (R5, one question, supersede path kept), verification (six `none` rows, no Test Plan), light-shape (one agentic phase): all honoured; nothing contradicted or invented.
regex (R9): `\b\w+token` is anchored at a word boundary, so each word is scanned in linear time and nothing goes quadratic. `maxTokens:`, `tokenizer` and a `/token` path segment stay unmasked; nothing found.
verified:
- packages/fr/src/fr/file_lock.py:17-67 — FileLockError, FileLockHeld, FileLockUnconfirmed, exclusive_file_lock (path.open("a"), probe by path)
- packages/fr/src/fr/capacity/ledger.py:205-229 — the capacity lock goes through exclusive_file_lock; FileLockError and OSError become CapacityError (root ~/.cache/fr/host, placement/modes.py:42)
- packages/fr/src/fr/triage/operation_lock.py:52-61 — replacement_scope_lock has no OSError handler
- packages/fr/src/fr/triage/operation_lock.py:115-124,129-182 — state_lock_holder reads the note with read_text; _take maps FileLockError and OSError to StateLockUnenforced
- packages/fr/src/fr/triage/state_home.py:259-282 — hold_shared opens path.open("a") itself
- packages/fr/src/fr/triage/claim_writes.py:54-72 — quiet_block reads client_policy; _gate
- packages/fr/src/fr/triage/claim_sync.py:46-58,205-260 — ClaimEnv fields; execute calls claim, refresh, settle_closed, release
- packages/fr/src/fr/commands/triage_claim_cmd.py:263,353,435 and commands/triage_cmd.py:1276 — take, release and settle_closed callers with no checkout (claim group, clean-labels)
- packages/fr/src/fr/triage/wave_driver_reach.py:249-267 — WaveDriver.policy (local_policy else remote_policy; str on SettingsError)
- packages/fr/src/fr/triage/wave_driver_snapshot.py:492-505 — _claim_plan builds the env through ports.claim_env
- packages/fr/src/fr/triage/batch_dispatch.py:785-787 — the tracking and placement gates, then ports.claim_env
- packages/fr/src/fr/triage/batch_preflight.py:137-170 — the dispatch tracking gate uses require_forge(checkout.path, labels and comments)
- packages/fr/src/fr/settings/remote.py:31-61,62-67,97-123 — RepoPolicy.first_block, local_policy, remote_policy, client_policy
- packages/fr/src/fr/git_policy/writer.py:29-32,44-56,75-150 — WriteKind, _SETTING, RemoteWrite, RemoteWriteGate (modes keyed by kind; approve; modes property)
- packages/fr/src/fr/placement/move.py:167,898 — stores and reads gate.modes
- packages/fr/src/fr/triage/batch_adopt.py:203-204,346-361,398-420,617-638 — _placement_gate, _rename_gate, writes and approve, close_pr and delete_branch steps
- tests/unit/test_tripwire_forge_writes.py:26-30 — WRITE_METHODS lacks close_pr and delete_branch; the only call sites are batch_adopt.py:400,418
- packages/fr/src/fr/git_policy/sites.py:87-90 — adopt postures
- packages/fr/src/fr/epic/guards.py:59-83,86-117 — _run_config and its caller
- packages/fr/src/fr/triage/config_trust.py:53 — the module exists (for_read); reviewed_config and trusted_accounts are new
- packages/fr/src/fr/triage/model.py:885-892 — claim_trusted
- packages/fr/src/fr/commands/debt_cmd.py:24,229,290-326 — BOT_LOGINS import, _login, _trusted (exact lower-cased set)
- packages/fr/src/fr/real_ghclient.py:539-549 and real_ghrestclient.py:220-230,1565-1576 — debt issue authors come from REST (`login` plus `is_bot` from type)
- packages/fr/src/fr/real_ghclient.py:226-254 and real_ghrestclient.py:305-327 — comment records carry is_bot (GraphQL __typename, REST type)
- packages/fr/src/fr/commands/acceptance_cmd.py:305-326,385-394 — _login strips the bot spelling; _own_logins; own-comment lookup
- packages/fr/src/fr/triage/logins.py:58-78 — record_is_bot, matches (a listed bot needs a bot author)
- packages/fr/src/fr/triage/debt.py:71-88 and triage/intake.py:29,52-63 — BOT_LOGINS readers use matches(author, None, ...)
- packages/fr/src/fr/triage/collect.py:369-374,556-574,580-586 — _login, _issue (author string), _admitted
- packages/fr/src/fr/debt/render.py:22,53-61,75-86 — BOT_LOGINS, _TOKEN_PARAM, redact (the only token masker)
- packages/fr/src/fr/archive_followups.py:597-623,655-671 — is_owned_issue and owned_owed_key (exact login), the _existing_owed caller
- packages/fr/src/fr/commands/journal_cmd.py:952-959 — the journal resolve caller
- packages/fr/src/fr/gatebackfill/apply.py:152-169, candidates.py:375-384, close.py:290-294,359-402,529, trackers.py:55-60,120-147 — every `me: str` trust site
- packages/fr/src/fr/commands/gate_cmd.py:328-340 — _require_fr_pass, excluded on purpose
- packages/fr/src/fr/triage/wave_driver_execute.py:761-815 — the driver gate pass calls close_gate_trackers
- tests/unit — every test file the plan names exists (test_debt_render, test_debt_issue, test_triage_login_sites, test_file_lock, test_triage_state_write_lock, test_capacity_ledger, test_triage_state_sync, test_triage_claim_writes, test_batch_adopt_push_gate, test_tripwire_forge_writes, test_tripwire_product_push, test_placement_move_push_gate, test_gatebackfill_{apply,closes,candidates,trackers}, test_gate_close_trackers, test_tripwire_module_budget, test_triage_driver_layering, test_import_direction)
- docs/herdr-control-sessions.md, docs/gate-backfill.md, docs/merge-protection.md, docs/explainers/fr-wave-driver.md — the pages P1.T7.S1 names exist
- acceptance.yaml — six rows, ids equal to the spec's Verification and to 01.yaml's acceptance list, origins covering R1-R10

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-25T11:25:39+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The move lock in state_home._move_lock is an exclusive_file_lock caller that the spec and plan both miss

Spec Design, Locks: every refusal of the open is a FileLockUnsafe, and _move_lock is named among the callers that wrap it with FR_TRIAGE_LOCK_DIR. Its tests are in 'Tests beside the plan's'.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-25T11:25:39+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: An empty FR_TRIAGE_LOCK_DIR makes the operation locks use the current directory, which R3 would now tighten

R3 and the Design: an empty FR_TRIAGE_LOCK_DIR means the default for every triage lock, through one function; a test pins it.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-25T11:25:39+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The lock-file check accepts a hard link to another file of the user's, and the spec's Design leaves out the non-blocking open

R2 refuses a second hard link and an entry that would block the open; the message names the file and says to remove it. The Design names O_NONBLOCK and judges before it changes a mode.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-25T11:25:39+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The claim policy for batch cancel is undefined when the batch never dispatched, and the plan has no cancel test

Design, Claims: a dispatched cancel uses its checkout's policy, one that never dispatched reads it through the forge; both cases are in the tests section, and the function lives in claim_sync.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-25T11:25:39+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: Reusing the epic reader unchanged would let a forge read failure abort `fr debt issue`, contrary to R8

Design, Trust: trusted_accounts catches the forge's errors as well as an invalid configuration, and the epic wording stays with guards.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-25T11:25:39+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The Design shape leaves out modules that the Design text changes

The Design shape lists journal_cmd, triage_batch_cmd, wave_driver_ports and wave_driver_execute.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-25T11:25:39+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The plan's trust tests leave out R8 for the backfill and the driver's gate pass, and name files that do not exist

The missing tests are in the spec's section 'Tests beside the plan's', which says the spec holds where the two differ; the plan file is unchanged.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-25T11:26:02+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  adopt-asks-before-close-and-delete: none
  camel-case-tokens-are-masked: none
  claims-follow-the-commands-policy: none
  debt-bot-is-known-by-account-type: none
  debt-writes-trust-pr-authors: none
  lock-files-are-private: none
row_kinds:
  adopt-asks-before-close-and-delete: none
  camel-case-tokens-are-masked: none
  claims-follow-the-commands-policy: none
  debt-bot-is-known-by-account-type: none
  debt-writes-trust-pr-authors: none
  lock-files-are-private: none
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=leftovers-feat-batch-forge-writes-ed6c1756ac93-e68420fb created=2026-12-25T14:39:41+00:00 decided_by=operator -->
### leftovers-feat-batch-forge-writes-ed6c1756ac93-e68420fb · decision · Grow
