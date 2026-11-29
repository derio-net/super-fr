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
