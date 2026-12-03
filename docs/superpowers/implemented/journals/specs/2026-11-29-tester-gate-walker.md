<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-tester-gate-walker

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-29T18:40:55+00:00 input=true -->
### operator-brief · discovery · The operator brief: super-fr#1310

Issue derio-net/super-fr#1310 (redacted: a third-party org and repo became example-org/label-printer; the reference script is omitted).

Title: fr tester gate: an interactive, idempotent walker for the tester gate's Test Plan (sibling of #1220's fr ops gate)

## Problem

A run whose spec declares `gate: tester` ends at a **Test Plan the operator walks by hand**: real devices, real paper, real eyes. Today fr's close-out brief (`fr pickup --run`) prints the steps and three `fr closeout outcome --step N --ran|--owed|--na …` lines per step. Then the operator has to:

- work out which parts of each step a machine could check, and check them by hand (or not at all);
- remember which steps they already recorded (a second `--ran` is refused; an owed one needs `--supersede`);
- know that `fr closeout outcome` **commits** its journal entry, so it must run on a non-default branch (the warning: *"commit it on a branch, not the default branch"*). Run from the base clone as the brief says, it lands on `main`;
- then find `fr gate pass --pr <n> --gate tester --notes …` on their own.

The devops gate already has this solved end to end (`fr ops gate`, from #1220). The tester gate has nothing like it.

## Evidence: run `2026-11-01-feat-label-designer-ux` (example-org/label-printer#3)

Six Test Plan steps, all on a real Dymo LabelWriter 450: print on two stocks in both orientations, dithered and thresholded images, history surviving a container restart, then re-print. The operator asked for *"an interactive, idempotent script I can run that takes care of the automatable stuff … and the manual one (me opening the web page and testing it with the script recording each step)"*. The ad-hoc answer (sanitized copy below) worked on the first real run and passed the gate. Its live checks:

- **Deployed build:** a v2-only endpoint returns 200 (it was 404 while the old build was still deployed, so the script stopped with a pointer to the deploy issue and recorded nothing); the printer reports idle on USB.
- **"Was the right thing printed":** for each step it finds a label printed *since that step began* (`last_printed_at`) on the expected stock and orientation, with the expected blocks. A label already in the history can't satisfy a step by accident.
- **Persistence across a restart:** it saves the history before the restart and diffs it after. It checks stock, orientation and images per label, and that thumbnails and uploaded images are served. Then: re-print bumped `print_count` instead of creating a duplicate.
- **Human-only part:** "does the paper match the preview?", answered `y` / `f` (fail, recorded as owed "FAILED: …") / `o` / `n` / `s`.

A real-world wrinkle it handled: the operator had **99010** stock, not the spec's **30252**. They're the same 28×89 mm label (same CUPS media), so the step ran as written, with the substitution noted in the evidence. A generated script needs a way to record "ran, with this deviation".

## Proposal: `fr tester gate --run <id>` (name open)

Shape it on `fr ops gate`, so an operator learns one model:

- **Preview by default, `--yes` to act; terminal-only; resumes at the first unrecorded step.** It reads the existing journal: steps recorded `ran`/`na` are skipped, `owed` ones are walked again and recorded with `--supersede`.
- **It records on a non-default branch.** Either the archive workspace (`chore/archive-<run>`), so outcomes travel with the housekeeping PR, or its own branch. Never on `main`.
- **Test Plan steps gain optional machine fields**, in the spirit of `check:` in #1220. For example:
  - `auto:`: a read-only probe whose output becomes part of the evidence;
  - `since:`: "only count evidence newer than this step's start", saved so a re-run still sees an earlier attempt's prints;
  - `snapshot:` / `compare:`: a before/after pair for restart- or migration-style steps.

  A step without them is purely human, and fr still prompts and records it.
- **The human verdict is always the operator's.** An auto-check can *support* a `ran` but never replace the human judgement the step exists for. The script let the operator say "continue anyway" when the auto-check couldn't confirm; that was recorded in the evidence.
- **At the end:** a preview of `fr gate pass --gate tester`, a confirmation, then `--yes`. Then it hands off to `fr archive`.
- **Acceptance tie-in:** rows with `verify: live` that the walked steps prove could be offered `set-status --status walked --walk …` (in this run: `ldx-print-orientation`, `ldx-print-mono`). Open question: what `--model` means when a human judged the result (I used `operator`).

## Relationship to #1220 (please keep these in sync)

The two have different targets and may end up working very differently. #1220 / `fr ops gate` applies **operations** (idempotent changes with a `check:` that proves them); this issue walks **acceptance steps** (observations, many needing a human). But they share problems, and the solutions should inform each other:

- **Resume and idempotency:** a stage/step ledger, re-runs that skip what's done, supersede for owed. `fr ops gate` already keeps per-stage state outside checkouts (`~/.local/state/fr/ops-gate/`).
- **"Merge has landed" and "the deployed thing is the merged thing":** #1220's post-merge readiness. Here, step 1 had to prove the print server ran the new build before any paper step meant anything. The deploy lived in a *different repo* (the infra repo bumps a pinned app ref), which neither flow models today.
- **Vacuous checks:** #1220's `vacuous_if:`. The "printed since" window and the negative cases (a missing print, a missing re-print, a label lost across a restart) exist because a probe that can't fail proves nothing.
- **Where records land:** a non-default branch, committed by fr. Both flows hit this.
- **Shared gate model:** `fr gate pass` for both; a run whose spec has both `gate: devops` and `gate: tester` should walk one after the other, without the operator having to work out the order.

## Reference implementation (sanitized)

LAN address, VM hostname and local paths replaced with placeholders. Bash 3.2-safe (macOS), shellcheck-clean, with an embedded Python checker. The checker was tested against the app's fake-CUPS dev server for both positive and negative cases before the live run.

(The issue's 308-line reference script, `tester-gate.sh`, is omitted here; it is on the issue.)

Refs #1220, example-org/label-printer#3, example-org/label-printer#8.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

<!-- fr:journal kind=decision scope=spec id=q-command-name created=2026-11-29T18:40:55+00:00 decided_by=operator -->
### q-command-name · decision · The walker is `fr tester gate --run <id>`

Round 1 Q1, answered by the operator: a new `fr tester` group with `gate`, mirroring `fr ops gate`.

<!-- fr:journal kind=decision scope=spec id=q-records-branch created=2026-11-29T18:40:55+00:00 decided_by=operator -->
### q-records-branch · decision · Records in the archive workspace, end to end

Round 1 Q2, answered by the operator: bring up or reuse `chore/archive-<slug>`, record every outcome there, offer the gate pass, then `fr archive` and the housekeeping PR, as `fr ops gate` stage 8 does.

<!-- fr:journal kind=decision scope=spec id=q-probe-scope created=2026-11-29T18:40:55+00:00 decided_by=operator -->
### q-probe-scope · decision · The full probe set ships now

Round 1 Q3, answered by the operator: a probe, the since window and the snapshot/compare pair, all in this PR. The human verdict stays the operator's.

<!-- fr:journal kind=decision scope=spec id=q-gate-order created=2026-11-29T18:40:55+00:00 decided_by=operator -->
### q-gate-order · decision · The order of the gates depends on the change: environments

Round 1 Q4, answered by the operator in their own words: the order depends on the issue. A change with staging and production has four gates: ops@staging, tester@staging, ops@prod, tester@prod.

<!-- fr:journal kind=decision scope=spec id=q-verification created=2026-11-29T18:40:55+00:00 decided_by=operator -->
### q-verification · decision · Verified by the candidate strategy

Round 1 Q5, answered by the operator: unit tests with a fake terminal, plus a candidate walk scenario that drives both walkers on a fixture run.

<!-- fr:journal kind=decision scope=spec id=q-run-gate created=2026-11-29T18:40:55+00:00 decided_by=operator -->
### q-run-gate · decision · This run carries `gate: tester`

Round 1 Q6, answered by the operator: one post-merge Test Plan step, an operator walks a real run with the released command.

<!-- fr:journal kind=decision scope=spec id=q-environments created=2026-11-29T18:40:55+00:00 decided_by=operator -->
### q-environments · decision · Environment-scoped gates

Round 2 Q1, answered by the operator: gate instances per environment (`gate:tester@staging`, ...), each with its own labels and passed separately, read by release status, the driver and the board. Chosen over Test-Plan-order sequencing with one label per gate kind.

<!-- fr:journal kind=decision scope=spec id=q-probe-trust created=2026-11-29T18:40:55+00:00 decided_by=operator -->
### q-probe-trust · decision · A host-side trust grant for probes

Round 2 Q2, answered by the operator: as `fr ops trust`, show every probe once, store a grant outside the repo for that exact set, ask again when it changes.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-11-29T18:40:55+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · probes run PR-authored commands on the operator host under a trust grant, and outcomes must be judged without PR-carried evidence

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-29T18:40:55+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · two walkers hand off through forge labels and host state; every unreadable label, state file or probe must refuse, not pass

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2026-11-29T18:40:55+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: design-risk. Round 1 answers chose the full probe set and said the devops/tester order depends on environments (ops@staging, tester@staging, ops@prod, tester@prod); fr has no environment concept, so round 2 settled how far environments go and how probes get consent.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The last walker's archive cannot see the other walker's outcomes on a second unmerged branch

R8/R11/R16 put devops outcomes on chore/ops-<slug> and tester outcomes on chore/archive-<slug>; fr archive holds until every step has an outcome (run/closeout.py:232-233), and both PRs edit the same spec journal.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The wave driver's automatic gate pass skips R6's order refusal

pr_gates.py:44-56 and wave_driver_execute.py:701-713 pass through fr.verification.labels.pass_gate, not fr gate pass.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The order check needs the declared environments, which labels do not carry

instance_order needs the spec's environments; gate_cmd.py:171-182 passes the tester path with no checkout.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The list of gate-ledger and gate-name readers is incomplete

triage/ledger.py, pr_gates.py:45-49, gatebackfill/candidates.py, trackers.py, close.py, ops/gate.py:1637/1647/1752, exit.py:63-64/85, triage_batch_cmd.py:2015 were missing.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · Op promotion adds an unscoped devops instance even when every op is env-scoped

exit.py:132-142 _promote adds devops whenever the plan has an op.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The untagged-step rule differed from the code and was undefined under an env-scoped run gate

testplan.py:16-24 prefers devops when the exit holds it.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Per-instance stages left label predicates and the queue barrier unspecified

gate.py:1740-1752, 1103-1114, 1626-1664, 1784/1849.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · A step the PR head recorded as ran needs --supersede

closeout_cmd.py:155-157 refuses any recorded step without --supersede.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The probe trust fingerprint was weaker than ops trust and its store could collide

trust.py:44-49,135-152 (CODE_KEY), 250-261 (dirty_paths), 308-317 (repo_key).

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · An unreadable walker state file was unspecified

gate.py:313-318 turns corrupt JSON into {}.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · A tester housekeeping PR that does not archive might never be admitted to the queue

operator_entries.py:83 admits chore/ops- heads; batch_drive.py:1028-1036 attributes chore/archive-* PRs that change the run file or plan journal.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-11-29T18:49:18+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The Design shape left out modules the Design requires

plan_review/checks.py, cli.py and the s2/s4 modules were absent.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-11-29T18:49:18+00:00 -->
### spec-review · review · independent spec review: 12 findings, all in scope, all fixed

fr-spec-reviewer checked the spec against the eight operator decisions (each honoured) and the code it names; 12 findings (s1-s12), all in scope, each fixed in the spec.

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-11-29T18:49:18+00:00 lens=simplicity step=spec-review -->
### lens-simplicity-1 · lens · environment-scoped instances touch about 25 readers and two walkers that hand off; check for a smaller cut that still meets q-environments

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The last walker's archive cannot see the other walker's outcomes on a second unmerged branch

R8, R8a, R11: one evidence branch per run (the ops branch when any devops instance exists, else chore/archive-<slug>), one shared push lease, the last walker archives and opens the one PR; the -<k> suffix is gone.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The wave driver's automatic gate pass skips R6's order refusal

R6 puts the order check in pass_gate, the one path; both modules are in the reader list and the shape.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The order check needs the declared environments, which labels do not carry

R6a: environments read from the run's spec at the default ref; an env-scoped label with no run or unreadable spec is refused.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The list of gate-ledger and gate-name readers is incomplete

Background list, R5 and the Design shape now name every one, with the base-gate or equal-instance rule.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: Op promotion adds an unscoped devops instance even when every op is env-scoped

R2a: promotion adds devops@<env> per op env and unscoped devops only for ops with no env.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The untagged-step rule differed from the code and was undefined under an env-scoped run gate

Background restates the code's rule; R2 keeps it without environments and refuses untagged steps when environments are declared.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Per-instance stages left label predicates and the queue barrier unspecified

R7 and the Design: stage 6 reads gate:<instance>-passed, postmerge-done after the first devops instance, stage 7 auto-pass per tester instance, a GateResult.handoff distinct from waiting.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: A step the PR head recorded as ran needs --supersede

R12 and walker stage 4: --supersede whenever the step has any outcome.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The probe trust fingerprint was weaker than ops trust and its store could collide

R21 and the Design: the same fingerprint with the code tree and dirty refusal, under its own root FR_TESTER_TRUST_DIR.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: An unreadable walker state file was unspecified

R17: an unreadable state file or missing snapshot refuses, exit 2, naming the file and --reset-step; R20 states the timeout result.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: A tester housekeeping PR that does not archive might never be admitted to the queue

With one evidence branch (s1): devops runs land on the admitted chore/ops- branch; tester-only runs always archive, so their PR is attributed. Stated in the Design.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-11-29T18:49:18+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The Design shape left out modules the Design requires

Added to the Design shape.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-29T18:49:20+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  tgw-answers: tester
  tgw-gate-instances: tester
  tgw-gate-pass-order: tester
  tgw-handoffs: tester
  tgw-ledger-instances: tester
  tgw-live-walk: tester
  tgw-ops-gate-per-env: tester
  tgw-probe-trust: tester
  tgw-probes: tester
  tgw-walker: tester
row_kinds:
  tgw-answers: candidate
  tgw-gate-instances: candidate
  tgw-gate-pass-order: candidate
  tgw-handoffs: candidate
  tgw-ledger-instances: candidate
  tgw-live-walk: live
  tgw-ops-gate-per-env: candidate
  tgw-probe-trust: candidate
  tgw-probes: candidate
  tgw-walker: candidate
run_gate: tester
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-tester-gate-walker-p2 created=2026-11-29T18:54:35+00:00 -->
### phase-split-2026-11-29-tester-gate-walker-p2 · decision · ask: every gate-ledger reader and the one pass path with its order check (R5, R6, R6a) is its own reviewable ask

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-tester-gate-walker-p3 created=2026-11-29T18:54:37+00:00 -->
### phase-split-2026-11-29-tester-gate-walker-p3 · decision · ask: the DevOps stage per instance, its hand-off and the shared evidence branch (R7, R8, R8a)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-tester-gate-walker-p4 created=2026-11-29T18:54:39+00:00 -->
### phase-split-2026-11-29-tester-gate-walker-p4 · decision · ask: the fr tester gate walker itself (R9-R17, R22)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-tester-gate-walker-p5 created=2026-11-29T18:54:41+00:00 -->
### phase-split-2026-11-29-tester-gate-walker-p5 · decision · ask: probes, probe trust, the candidate scenario and the guide (R18-R21, R23)

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-29-tester-gate-walker-p1 created=2026-11-29T18:54:43+00:00 -->
### tier-2026-11-29-tester-gate-walker-p1 · decision · hard: new gate grammar every gate reader relies on, plus three artifact-kind bumps with migrations

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-29-tester-gate-walker-p2 created=2026-11-29T18:54:45+00:00 -->
### tier-2026-11-29-tester-gate-walker-p2 · decision · hard: changes the gate ledger read by release status, the merge queue and the driver, and adds the pass-order gate

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-29-tester-gate-walker-p3 created=2026-11-29T18:54:47+00:00 -->
### tier-2026-11-29-tester-gate-walker-p3 · decision · hard: reworks the DevOps stage sequencer's stage state, lease and archive, a gate path operators rely on

<!-- fr:journal kind=decision scope=spec id=exit-change-1 created=2026-11-30T15:17:40+00:00 -->
### exit-change-1 · decision · exit change: row tgw-gate-instances -> gate tester

restating the row gate so the operator's none answer is recorded

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']

```yaml
answered_by: operator
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-2 created=2026-11-30T15:17:53+00:00 -->
### exit-change-2 · decision · exit change: row tgw-ledger-instances -> gate tester

restating the row gate so the operator's none answer is recorded

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']

```yaml
answered_by: operator
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-3 created=2026-11-30T15:18:06+00:00 -->
### exit-change-3 · decision · exit change: row tgw-gate-pass-order -> gate tester

restating the row gate so the operator's none answer is recorded

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']

```yaml
answered_by: operator
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-4 created=2026-11-30T15:18:18+00:00 -->
### exit-change-4 · decision · exit change: row tgw-ops-gate-per-env -> gate tester

restating the row gate so the operator's none answer is recorded

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']

```yaml
answered_by: operator
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-5 created=2026-11-30T15:18:31+00:00 -->
### exit-change-5 · decision · exit change: row tgw-walker -> gate tester

restating the row gate so the operator's none answer is recorded

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']

```yaml
answered_by: operator
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-6 created=2026-11-30T15:18:43+00:00 -->
### exit-change-6 · decision · exit change: row tgw-answers -> gate tester

restating the row gate so the operator's none answer is recorded

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']

```yaml
answered_by: operator
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-7 created=2026-11-30T15:18:56+00:00 -->
### exit-change-7 · decision · exit change: row tgw-handoffs -> gate tester

restating the row gate so the operator's none answer is recorded

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']

```yaml
answered_by: operator
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-8 created=2026-11-30T15:19:08+00:00 -->
### exit-change-8 · decision · exit change: row tgw-probes -> gate tester

restating the row gate so the operator's none answer is recorded

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']

```yaml
answered_by: operator
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-9 created=2026-11-30T15:19:20+00:00 -->
### exit-change-9 · decision · exit change: row tgw-probe-trust -> gate tester

restating the row gate so the operator's none answer is recorded

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']

```yaml
answered_by: operator
lowered: []
```

<!-- fr:journal kind=decision scope=spec id=exit-change-10 created=2026-11-30T16:40:18+00:00 -->
### exit-change-10 · decision · exit change: row tgw-gate-instances -> gate none

operator answer 2026-11-30: proven pre-merge by CI and the candidate walk; only tgw-live-walk holds the tester gate

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']
lowered with an operator answer: row tgw-gate-instances: the `tester` gate is now `none`

```yaml
answered_by: operator
lowered:
- tgw-gate-instances:gate
```

<!-- fr:journal kind=decision scope=spec id=exit-change-11 created=2026-11-30T16:40:48+00:00 -->
### exit-change-11 · decision · exit change: row tgw-ledger-instances -> gate none

operator answer 2026-11-30: proven pre-merge by CI and the candidate walk; only tgw-live-walk holds the tester gate

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']
lowered with an operator answer: row tgw-ledger-instances: the `tester` gate is now `none`

```yaml
answered_by: operator
lowered:
- tgw-ledger-instances:gate
```

<!-- fr:journal kind=decision scope=spec id=exit-change-12 created=2026-11-30T16:41:15+00:00 -->
### exit-change-12 · decision · exit change: row tgw-gate-pass-order -> gate none

operator answer 2026-11-30: proven pre-merge by CI and the candidate walk; only tgw-live-walk holds the tester gate

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']
lowered with an operator answer: row tgw-gate-pass-order: the `tester` gate is now `none`

```yaml
answered_by: operator
lowered:
- tgw-gate-pass-order:gate
```

<!-- fr:journal kind=decision scope=spec id=exit-change-13 created=2026-11-30T16:41:33+00:00 -->
### exit-change-13 · decision · exit change: row tgw-ops-gate-per-env -> gate none

operator answer 2026-11-30: proven pre-merge by CI and the candidate walk; only tgw-live-walk holds the tester gate

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']
lowered with an operator answer: row tgw-ops-gate-per-env: the `tester` gate is now `none`

```yaml
answered_by: operator
lowered:
- tgw-ops-gate-per-env:gate
```

<!-- fr:journal kind=decision scope=spec id=exit-change-14 created=2026-11-30T16:41:50+00:00 -->
### exit-change-14 · decision · exit change: row tgw-walker -> gate none

operator answer 2026-11-30: proven pre-merge by CI and the candidate walk; only tgw-live-walk holds the tester gate

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']
lowered with an operator answer: row tgw-walker: the `tester` gate is now `none`

```yaml
answered_by: operator
lowered:
- tgw-walker:gate
```

<!-- fr:journal kind=decision scope=spec id=exit-change-15 created=2026-11-30T16:42:09+00:00 -->
### exit-change-15 · decision · exit change: row tgw-answers -> gate none

operator answer 2026-11-30: proven pre-merge by CI and the candidate walk; only tgw-live-walk holds the tester gate

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']
lowered with an operator answer: row tgw-answers: the `tester` gate is now `none`

```yaml
answered_by: operator
lowered:
- tgw-answers:gate
```

<!-- fr:journal kind=decision scope=spec id=exit-change-16 created=2026-11-30T16:42:36+00:00 -->
### exit-change-16 · decision · exit change: row tgw-handoffs -> gate none

operator answer 2026-11-30: proven pre-merge by CI and the candidate walk; only tgw-live-walk holds the tester gate

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']
lowered with an operator answer: row tgw-handoffs: the `tester` gate is now `none`

```yaml
answered_by: operator
lowered:
- tgw-handoffs:gate
```

<!-- fr:journal kind=decision scope=spec id=exit-change-17 created=2026-11-30T16:44:58+00:00 -->
### exit-change-17 · decision · exit change: row tgw-probes -> gate none

operator answer 2026-11-30: proven pre-merge by CI and the candidate walk; only tgw-live-walk holds the tester gate

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']
lowered with an operator answer: row tgw-probes: the `tester` gate is now `none`

```yaml
answered_by: operator
lowered:
- tgw-probes:gate
```

<!-- fr:journal kind=decision scope=spec id=exit-change-18 created=2026-11-30T16:46:12+00:00 -->
### exit-change-18 · decision · exit change: row tgw-probe-trust -> gate none

operator answer 2026-11-30: proven pre-merge by CI and the candidate walk; only tgw-live-walk holds the tester gate

before: kinds ['candidate', 'live'], gates ['tester']
after: kinds ['candidate', 'live'], gates ['tester']
lowered with an operator answer: row tgw-probe-trust: the `tester` gate is now `none`

```yaml
answered_by: operator
lowered:
- tgw-probe-trust:gate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-01T08:08:58+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: After the release, an operator walks a real merged run with a tester gate and at least one probe using the released `fr tester gate --run <id>`: preview, then `--yes` to the gate pass, with one deliberate `stop` and a rerun that resumes at the stopped step. Probe trust is granted once, and the outcomes land on `chore/archive-<slug>`, not on `main`.

Evidence: https://github.com/derio-net/super-fr/pull/1809#issuecomment-7304786355
