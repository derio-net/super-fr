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
