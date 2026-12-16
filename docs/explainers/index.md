---
title: "fr: agent work you can merge"
tldr: |
  fr turns one goal into one reviewed pull request. The agent works in an isolated
  workspace, a separate reviewer checks each stage, and you keep the merge and every
  step that should not be automated. The same pipeline then scales to a backlog, with
  exit gates that hold the final release and a driver that runs batches in waves.
standalone: true
standalone_style: broadsheet
layout: landing
hero:
  eyebrow: "super-fr"
  headline: "Give an agent a goal. Merge a PR you trust."
  subline: "fr turns one goal into one reviewed pull request, built in an isolated workspace and checked by a separate reviewer at every stage. You answer one question round up front, and the merge stays yours. Then it carries a whole backlog through gates and waves."
  command: "/fr-goal add rate limiting to webhooks"
  terminal:
    - {kind: prompt, text: "/fr-goal add rate limiting to webhooks"}
    - {kind: out, text: "workspace ready: private worktree, sealed container"}
    - {kind: you, text: "answer the design questions, once"}
    - {kind: out, text: "spec and plan written, both reviewed"}
    - {kind: out, text: "phases built test-first, each one reviewed"}
    - {kind: ok, text: "pull request delivered, not merged"}
    - {kind: you, text: "you merge, then walk the Test Plan if there is one"}
  primary: {label: "See how a run works", href: "01-fr-goal.md"}
  secondary:
    - {label: "Install", href: "../reference/install.md"}
    - {label: "GitHub", href: "https://github.com/derio-net/super-fr"}
facts:
  - {figure: "1", caption: "question round before the build, rarely two"}
  - {figure: "1", caption: "pull request per goal"}
  - {figure: "0", caption: "self-merges: you merge"}
  - {figure: "2", caption: "post-merge gates that hold the final release until they are passed"}
covers:
  - plugins/super-fr/skills/fr-goal/SKILL.md
  - plugins/super-fr/defaults/workflows/fr-goal.yaml
  - plugins/super-fr/skills/fr-isolation/SKILL.md
  - packages/fr/src/fr/verification/exit.py
  - packages/fr/src/fr/commands/gate_cmd.py
  - packages/fr/src/fr/triage/batch_drive.py
  - scripts/release.py
reviewed: 2026-12-16 still true; the skills' shared paragraph adds that an empty per-feature answer of fr settings paths means no feature yet, start the run first (fix/quiet-fr-writes), a detail the page does not describe; 2026-12-16 still true after herdr-core-runner phase 3 review (a move onto herdr-core keeps the idle age of the batch; nothing here names it); 2026-12-16 still true; omp-subagent-model corrects the fr-goal skill's omp notes, which no claim here names; 2026-12-16 still true; omp-idle-and-answers changes only the fr-goal skill's omp question clause, which no claim here names; 2026-12-15 four harnesses now, omp added (omp-harness phase 6); 2026-12-15 still true; fr gate pass names a feature's cursor by its run, which no claim here names (clean-layout-run-id); 2026-12-15 still true; the quiet ops-gap check folds the pinned feature root over every merged feature's rows, so an amendment of another feature's row no longer refuses stage 1 (fix ops-gap-quiet-cross-feature-rows); 2026-12-13 still true; one module now says where each of fr's files is, and no file moved (fr-branch-layout); 2026-12-13 still true; gc keeps more workspaces and prints each decision as it is made (gc-fast-forwarded-branch); 2026-12-13 still true; under quiet fr finds the request label on fr-config, which no claim here names (quiet-ci-label); 2026-12-12 still true; no claim on this page changes (walks-after-merge); 2026-12-12 still true; under quiet a gate's own check counts a walk that waits for its label, which no claim here names (gate-after-move-to-quiet); 2026-12-09 still true after quiet-cutover phase 1 (the artifact root is named through one constant in tests and scripts; no behaviour changes); '2026-12-08 gate_cmd.py reads run cursors of every feature, no claim of the front page changed, still true; 2026-12-02 still true after run-leftovers-phase (a finding the change caused is still fixed, now also when the run filed it away); 2026-12-02 still true after queue-overlap-authority phase 2 (the merge queue order and trial hand-backs; nothing the front page claims changed); 2026-12-02 fr-goal gained one sentence on where a post-merge step goes, which no landing claim names (post-merge-steps R7) (still true after the merged fix/queue-trust-required-checks and restart-fresh-sessions); 2026-12-01 still true after restart-fresh-sessions phase 1 (a late close-out PR is adopted or shown as a duplicate; nothing the front page claims changed); 2026-12-01 gate-blockers-shared, the driver passes a gate only when its recorded steps, ops and rows all close it, else reports gate-held (R1-R5); 2026-11-30 still true after batch-driver-resilience (driver restart, lease release and CI re-run are fr-wave-driver''s to say, no claim here changed); 2026-11-30 still true after forge-text-redaction (the skills read an issue with fr triage issue show; no front-page claim changed); 2026-11-30 still true after the answer-reopened-scope trigger and the settle pending cap reached the fr-goal skill (batch-ci-evidence-truth R13, R17); 2026-11-30 still true; 2026-11-30 still true after batch-driver-truth phase 2 (the driver''s hand-back rules; 2026-11-29 still true; the skill now says a draft''s CI is deferred until deliver under a declared request label, and fr pr request-ci requests it (run-state-ci-cost R18), which this page does not describe; 2026-11-29 still true after the; 2026-12-05 still true after batch gate-truth-2 (fr gate pass fixes; no claim this page makes moved); 2026-11-30 closeout-across-release phase 2, still true; the front page names no close-out step order; 2026-12-02 still true after run-leftovers-phase (a finding the change caused is still fixed, now also when the run filed it away); 2026-12-02 still true after queue-overlap-authority phase 2 (the merge queue order and trial hand-backs; nothing the front page claims changed); 2026-12-02 fr-goal gained one sentence on where a post-merge step goes, which no landing claim names (post-merge-steps R7) (still true after the merged fix/queue-trust-required-checks and restart-fresh-sessions); 2026-12-01 still true after restart-fresh-sessions phase 1 (a late close-out PR is adopted or shown as a duplicate; nothing the front page claims changed); 2026-12-01 gate-blockers-shared, the driver passes a gate only when its recorded steps, ops and rows all close it, else reports gate-held (R1-R5); 2026-11-30 still true after batch-driver-resilience (driver restart, lease release and CI re-run are fr-wave-driver''s to say, no claim here changed); 2026-11-30 still true after forge-text-redaction (the skills read an issue with fr triage issue show; no front-page claim changed); 2026-11-30 still true after the answer-reopened-scope trigger and the settle pending cap reached the fr-goal skill (batch-ci-evidence-truth R13, R17); 2026-11-30 still true; 2026-11-30 still true after batch-driver-truth phase 2 (the driver''s hand-back rules; 2026-11-29 still true; the skill now says a draft''s CI is deferred until deliver under a declared request label, and fr pr request-ci requests it (run-state-ci-cost R18), which this page does not describe; 2026-11-29 still true after the #1520 driver move into fr/triage (the wave driver, dispatch and adopt moved behind DriverPorts, no behaviour change); 2026-11-28 still true; 2026-11-28 still true after tester-gate-auto-pass (no claim here names the gate pass); 2026-11-28 still true after ops-gate-truth phase 2 (a walked row also needs a passing latest walk; 2026-11-27 still true, module split only; 2026-11-27 still true after queue-followups phase 2 (no claim here names how an approval ends or waits); 2026-11-27 still true after queue-followups phase 1 (no claim here names close-out timing or the conflict probe); 2026-11-27 still true after batch closeout-state (a left-scope batch is closed out and the driver plans nothing for it; 2026-11-26 still true after landing-method (release.py counts a closed-unmerged landing; 2026-11-25 the shipped shapes moved to `plugins/super-fr/defaults/workflows/` (S1 R15), nothing else here changed; 2026-11-25 still true after ci-economy (no claim here names CI lanes, cancelled checks or the queue''s conflict rules); 2026-11-25 still true after batch merge-readiness phase 1 (no claim on this page names the queue''s admission rule); 2026-11-25 still true after ci-economy (no claim here names CI lanes, cancelled checks or the queue''s conflict rules); 2026-11-24 still true; 2026-11-24 still true; 2026-11-24 still true after wave-queue-gaps phase 1 (no claim on this page is about conflict hand-backs); 2026-11-24 still true after batch closeout-truth (no claim on this page is about close-outs); 2026-11-23 still true after pr-readiness-wait phase 1 (driver briefs gain one sentence; 2026-11-23 still true after triage-hardening phase 2 (an obsolete batch stage, dedupe skips set-apart issues; 2026-11-21 still true; 2026-11-20 still true after batch train-truth, the driver''s pass boundary, supervisor and hand-backs change no claim on this page; 2026-11-20 still true after wave-merge-queue phase 5 fixes (the merge train is gone, one queue per repo; 2026-11-20 still true after wave-merge-queue phase 2 (the queue planner replaces the train only for a repo with a queue config, none yet; 2026-11-19 still true after local-suite-cost (staged suite keeps the scenario tier; 2026-11-17 still true after batch triage-intake (an outside author''s issue is set apart and a batch holding one is blocked); 2026-11-17 still true after batch release-truth (the RC comparison point, the missing-Release retry); 2026-11-16 still true; gate_cmd.py and exit.py gained gate instances for specs that declare environments, which this front page does not detail; the linked exit-gates page does (tester-gate-walker R1-R6); no claim here changed); the fr-goal skill gained the stealth push rule (alacarte R10), nothing on this page names it; the claim on line 133 still holds); the driver and herdr pages say nothing contrary); no claim here names the spec sections, the PR body sections or the lens brief (show-me-visuals); no claim here names it); no claim here names the spec sections, the PR body sections or the lens brief (show-me-visuals); no claim here names a brief); no claim on this page changes); release.py''s protection-refusal hint now names the "require ci-ok" ruleset and setup-release-app.sh (release-app-hardening); a devops-gated deliver hands off to fr ops gate --run (gh#1614); fr-goal under a declared `tests ci` default); fr-goal learned that a discharged owed issue closes at merge. 2026-11-15 still true after batch gate-truth (gate pass exit code, ledger reads archived runs); no claim here names the train); the reupdate rule is gone)'
writing_standard: none
---

## How a run goes
<!-- landing:flow -->

<!-- site:figure run-pipeline -->

1. **Isolate.** The run moves into a private workspace before anything is written.
2. {you} **One question round.** You answer the design questions once, and the agent commits to a written spec.
3. **Spec, then plan.** Both are reviewed before any code exists.
4. **Build test-first.** One phase at a time, with a review inside every phase.
5. **Review at every stage.** A separate reviewer reads the spec, the plan and each slice.
6. **One pull request.** The agent delivers it and never merges it.
7. {you} **The manual phase.** Secrets, deploys and other risky steps are done by you, with the agent guiding.
8. {you} **Merge, then the Test Plan.** You merge, then walk the Test Plan, if there is one, to confirm what the agent cannot reach.

## One goal, one pull request you can trust
<!-- landing:act -->

Start with a single goal. Each of the four sections below is one reason the pull request at the end is worth your review.

## The agent cannot touch what it should not
<!-- landing:guarantee -->

> An agent with write access to your checkout can collide with your in-flight work, and the commands it generates run with your credentials.

**What you gain.** Your clone is never touched, and the agent only holds what its workspace was explicitly granted.

**How.** Every run happens in a private git worktree outside your clone, and by default its commands run in a sealed container with scoped credentials. A hook checks every edit against a marker in the workspace and refuses one aimed at your clone before it reaches disk.

<!-- site:figure isolation-boundary -->

[How isolation works](fr-isolation.md)

## It asks you once, then builds from a written spec
<!-- landing:guarantee -->

> You hand an agent a sentence and it starts coding. Whether it built what you meant is luck.

**What you gain.** Your intent is pinned down before the build, so nothing downstream has to guess it.

**How.** You answer one question round sized to the feature, and a second follows only when announced up front or when you ask. The result is a spec with numbered requirements, then a plan cut into phases whose steps have ids, so progress is a fact on disk.

[From an idea to a plan](fr-brainstorming-and-plan.md)

## A separate reviewer reads the work, at every stage
<!-- landing:guarantee -->

> An agent that grades its own work will pass it.

**What you gain.** Findings are caught while they are cheap, and a review you can trust is one the author did not write.

**How.**

- The spec, the plan and every implementation slice are reviewed before the work moves on.
- A phase's review has to name the separate reviewer that did it, never the agent that wrote the code.

[How a run is reviewed](01-fr-goal.md)

## One pull request, never self-merged
<!-- landing:guarantee -->

> Some steps should not be automated: creating a key, rotating a token, restarting a service.

**What you gain.** A pull request you review and merge, with the risky steps and the final check left in your hands.

**How.**

- The agent delivers the pull request and never merges it.
- Delivery has to name a test run the orchestrator ran itself. A finding the change caused is fixed; one it did not cause is filed and listed in the pull request for you.
- After the merge the agent can guide you through the manual Test Plan in the real environment.

[How a run is delivered](01-fr-goal.md)

## A whole backlog, run in waves
<!-- landing:act -->

Merging is not the end of the work, and one goal is not a backlog. These two sections cover what holds a release after the merge, and how many goals run at once.

## Merged is not done: the exit gates
<!-- landing:guarantee -->

> A green pull request cannot prove that the release installs on a clean machine, that a feature works against the real service, or that a secret was rotated.

**What you gain.** The work that cannot finish in the pull request is written on the merged pull request, and the final release waits for a person to pass it.

**How.**

- The gate comes from the run's spec, or DevOps is added when the plan has manual operations, and the merged pull request carries it as a label.
- While a gate is held, merges to main cut only release candidates. The final release is cut once none is held.
- You pass a gate, or the driver does once every row the Tester gate holds reads walked and its recorded steps and operations are closed. Otherwise the driver reports `gate-held` and names the walker.

<!-- site:figure gate-ledger -->

[How exit gates work](fr-exit-gates.md)

## A backlog, run in waves
<!-- landing:guarantee -->

> A single goal is easy to hand over. A backlog of twenty issues is a pile of bookkeeping.

**What you gain.** A ranked backlog becomes batches that each end in one pull request, run in waves that stop at a cap, and merged only when you approved them.

**How.**

- `fr triage` ranks the issues and groups related ones into batches, and each batch is one fr-goal run.
- `fr triage batch drive` dispatches the batches in waves, with at most four in flight by default.
- It merges a green batch pull request only once you label it `approved-fr`, and it keeps no state of its own, so you can stop it and start it again.

<!-- site:figure wave-of-batches -->

[The wave driver](fr-wave-driver.md)

## Also included
<!-- landing:grid -->

Smaller pieces of the same pipeline, each with its own page.

- **The acceptance matrix.** A list of what a person can do with the product, with an honest read of how well each claim is proven. [How claims are proven](fr-acceptance.md)
- **The cost audit.** Reads what the harness recorded and splits the money across activities and steps, without ever pricing a token by hand. [Auditing a run's cost](fr-audit.md)
- **Debugging.** Finds the cause first, in an isolated workspace, and delivers the fix as a reviewed pull request that pins the bug with a failing test. [Debugging with fr](fr-debugging.md)
- **The triage board.** Keeps your judgements about a backlog in a file, so a re-run costs only what is new. [Ranking a backlog](fr-triage.md)
- **The DevOps gate.** Each manual operation is a typed record with a probe, sequenced around the merge by `fr ops gate` at your terminal. [The DevOps gate](fr-devops-gate.md)
- **Four harnesses.** One command installs the CLI and the plugins for Claude Code, and the skills too where OpenCode, Hermes Agent or omp is present. [Install](../reference/install.md)

## The long read
<!-- landing:prose -->

If you want the whole argument in one page, [why fr is built around trust](why-fr.md) walks through the pipeline and the five properties each guarantee buys.

## Every page
<!-- landing:pages -->

The [acceptance report](./acceptance/) lists every business-level promise and how it is proven.

<!-- site:pages -->

## Try it
<!-- landing:cta -->

In any repo, this is the entry point to everything above. fr sets up the isolated workspace itself the first time.

`/fr-goal add rate limiting to webhooks`

[See how a run works](01-fr-goal.md) [Install](../reference/install.md)
