<!-- fr:journal-schema=4 -->
# Journal: 2026-12-02-hygiene-sweep

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-02T12:21:59+00:00 input=true -->
### brief · discovery · Operator brief: batch hygiene-sweep (10 issues, one PR)

/fr-goal batch hygiene-sweep — Batch `hygiene-sweep` of derio-net/super-fr: 10 issues, delivered as ONE pull request.
Batch title: Hygiene sweep: shared journal reader, public spec_table names, write guards, one CI falsy list, stale docs.
- #1727 Move journal_entries to fr.journal and use it for the hand-rolled journal reads (archive_followups, usage/compare, record/pr_body, triage/ledger); drop the duplicated "missing or unparseable" sentence from _spec_journal_entries's docstring.
- #1732 spec_table's underscore names are imported across modules (plan_ops, plan_rework, migrate): make them public or move them.
- #1733 plan_review/ is not in the write_text guard list; it writes nothing today, so the guard is latent.
- #1725 parse_as_utc body-scan guard would not catch a re-added copy of the removed readers; a broader heuristic (fromisoformat + replace(tzinfo=...)) hits run/telemetry parse_timestamp, triage/pacing_state _parsed, triage/quota budget_from_json, needing a decision first.
- #1800 trigger.py _SKIP_FALSY duplicates fr.ci_env.CI_FALSY.
- #1757 Supervisor.on_refusal swallows render failures with a bare pass.
- #1795 s1-followups spec wording: R1's "nothing else compares a version" reads as global while R7/R8 add shell and TypeScript comparisons.
- #1767 docs/explainers/01-fr-goal.md quiet/stealth passages still describe settings as a root settings.yaml on origin/fr or the tracking branch; S1 moved them to fr-config.
- #1756 docs/triage/README.md's export sentence is inaccurate.
- #1799 commit._default_branch docstring still describes four sources / steps 1-2 though it delegates to the three-source resolver.
Why together: Tier 4 simplicity and docs findings from waves 25-27; plan_ops modules, after arch-plan-ops-record.
Delivery rules: branch feat/batch-hygiene-sweep; draft PR once the spec is committed, one "Closes derio-net/super-fr#N" line per member; no member as a phase tracking_issue; the wave driver owns mergeability and CI (no fr pr settle loop); never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=q1-journal-reader-scope created=2026-12-02T12:21:59+00:00 decided_by=operator -->
### q1-journal-reader-scope · decision · Shared journal reader: convert the lenient copies only

Q: which reads should use the shared journal_entries? A (operator): lenient copies only.
Move journal_entries to fr.journal (also swallowing OSError, as both copies do) and convert archive_followups._entries and ops/holds._journal_entries. usage/compare, record/pr_body and triage/ledger fail closed on purpose and keep their reads. Spec R1, R2.

<!-- fr:journal kind=decision scope=spec id=q2-naive-utc-readers created=2026-12-02T12:21:59+00:00 decided_by=operator -->
### q2-naive-utc-readers · decision · Naive-as-UTC readers: route through parse_as_utc and widen the guard

Q: what happens to telemetry.parse_timestamp, pacing_state._parsed and quota.budget_from_json, and to the guard? A (operator): route + widen guard.
All three call parse_as_utc keeping their contracts (UTC conversion; pacing raises on a bad string); a scan fails any function outside utc_time.parse_as_utc calling both fromisoformat and .replace(tzinfo=...). Spec R5, R6.

<!-- fr:journal kind=decision scope=spec id=q3-shape created=2026-12-02T12:21:59+00:00 decided_by=operator -->
### q3-shape · decision · Shape: fr-goal-light, one agentic phase

Q: one agentic phase (fr-goal-light) or full fr-goal with several phases? A (operator): fr-goal-light, 1 phase.

<!-- fr:journal kind=decision scope=spec id=q4-verification created=2026-12-02T12:21:59+00:00 decided_by=operator -->
### q4-verification · decision · Verification: strategy none, CI tests; no gate

Q: how is this verified before merge, and who acts after merge? A (operator): strategy none with CI unit tests as proof, no Test Plan rows, no close-out gate, plus the two batch settle lines (wave driver owns conflicts and CI). Spec ## Verification.

<!-- fr:journal kind=decision scope=spec id=d-1795-already-fixed created=2026-12-02T12:21:59+00:00 decided_by=operator -->
### d-1795-already-fixed · decision · #1795 is already fixed in the archived s1-followups spec; closed with evidence, no edit

The archived spec's R1 now reads "Every Python reader below asks it; the shell and TypeScript readers apply the same rule to their own release version (R7)" — the scoping sr-12 asked for (sr-12-resolved: rewritten with sr-1's fix). Archives are frozen; the PR closes #1795 citing this.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R1/R2 survey misses a fourth lenient journal copy: ops/evidence._entries

target: spec. packages/fr/src/fr/ops/evidence.py:115-121 (_entries: missing/unparseable -> []), used at :144 (globbed plan journals) and :148-149 (read-resolved plan path).

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · archive_followups still needs the resolved path after the switch to journal_entries

target: spec. archive_followups.py:113/:121 (OpenEnd(..., path)) and :370/:390 (OwedEnd(..., path)); the Design's 'in place of _entries(resolve_journal_read_path(...))' would drop the path the end records store.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · R8's `{err or type(err).__name__}` never falls back: an exception is always truthy

target: spec. BaseException defines no __bool__; RuntimeError() prints an empty reason. Same idiom at triage/supervise.py:153.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R9 covers only the 'What is the quiet placement?' passage; 01-fr-goal.md:1748-1750 still says the switch commit is on `fr`

target: spec. placement/move.py:1218 calls quiet.write_switch, which writes .fr/settings.yaml on fr-config (quiet.py:1379-1410).

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · `fr settings init --quiet` option help still describes the orphan `fr` branch with a root settings.yaml

target: spec. commands/settings_cmd.py:53-54 versus init_quiet :122-128.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · [plan] P1.T7.S1 claims init --quiet refuses whenever origin has either branch; it builds fr-config from an old `fr` switch

target: plan. settings_cmd.py:147-152 (_create_from_old_switch :228-247), :153-158 (half-written finish refusal), :171-180 (refusal); quiet.py fetches both branches.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · [plan] P1.T1.S2's -k filter deselects test_plan_ops_split's journal_entries test

target: plan. -k applies to every path given; tests/unit/test_plan_ops_split.py:152 is deselected.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · [plan] phase files list omits repair.py and utc_time.py, which steps edit

target: plan. P1.T2.S2 edits repair.py:12's mention; P1.T4.S3 edits utc_time.py's module docstring.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · [plan] tasks T6 and T7 will hit the refactor gate: multi-step, no refactor step, no recorded reason

target: plan. record/gates.py:39-46; _prose.md's blanket sentence is not read by the gate.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-02T12:30:53+00:00 -->
### spec-plan-review-1 · review · independent spec+plan review: 9 findings (s1-s9, all in scope, all fixed)

Independent fr-spec-reviewer checked decisions q1-q4 and d-1795 against the spec, every named file:line, R5's contracts (routing keeps every behaviour; only _parsed's ValueError text changes, no test matches it), the R6 heuristic across packages/*/src (only the three R5 readers and utc_time trip it), R1's OSError widening (leans strict in the refactor gate and self-review; chosen by q1), R9-R11 docs claims, #1795 (archived R1 at :74 is already scoped), and the plan's steps. Raised s1-s9; all fixed in the spec and plan.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R1/R2 survey misses a fourth lenient journal copy: ops/evidence._entries

R1/R2 and Design: fr.journal gains entries_at(path); ops/evidence._entries goes and both its uses (globbed and resolved) call entries_at. Plan P1.T1.S1/S2 test and convert it.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: archive_followups still needs the resolved path after the switch to journal_entries

Design and P1.T1.S2: archive_followups keeps path = resolve_journal_read_path(...) for OpenEnd/OwedEnd and calls entries_at(path); journal_entries is entries_at of the resolved path, so nothing resolves twice.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: R8's `{err or type(err).__name__}` never falls back: an exception is always truthy

R8 and Design: str(err) or type(err).__name__, also at _best_effort (:153); P1.T6.S1 adds empty-message cases for both.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R9 covers only the 'What is the quiet placement?' passage; 01-fr-goal.md:1748-1750 still says the switch commit is on `fr`

R9 widened to every passage describing the switch, naming the placement-move passage; P1.T7.S1 names it with the code to read.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: `fr settings init --quiet` option help still describes the orphan `fr` branch with a root settings.yaml

R9 now covers the --quiet option help; Design lists commands/settings_cmd.py; P1.T7.S1 edits it; files list includes it.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: [plan] P1.T7.S1 claims init --quiet refuses whenever origin has either branch; it builds fr-config from an old `fr` switch

P1.T7.S1 rewritten with the checked facts (builds fr-config from an old fr switch; finish refusal on a half-written fr-config; refuses on both / non-switch fr / no origin / local branch; fetches both, reads fr-config first). R9 states the same.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: [plan] P1.T1.S2's -k filter deselects test_plan_ops_split's journal_entries test

P1.T1.S2 runs test_plan_ops_split.py with no -k and points its journal_entries import at fr.journal.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: [plan] phase files list omits repair.py and utc_time.py, which steps edit

Phase files add repair.py, utc_time.py, ops/evidence.py and commands/settings_cmd.py; estimate 500.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: [plan] tasks T6 and T7 will hit the refactor gate: multi-step, no refactor step, no recorded reason

P1.T6.S2 and P1.T7.S3 tell the executor to record refactor reasons for P1.T6 and P1.T7 in the phase's step record.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-02T12:30:54+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  hygiene-supervisor-reports-board-render-failure: none
row_kinds:
  hygiene-supervisor-reports-board-render-failure: none
run_gate: none
run_kind: none
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-02T15:19:31+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: None: every requirement is proven by CI tests or by reading the changed text before merge; no row needs a released build.

Reason: spec: every requirement proven by CI tests or by reading the changed text before merge; no row needs a released build
