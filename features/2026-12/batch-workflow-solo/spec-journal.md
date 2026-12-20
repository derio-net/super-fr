<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-workflow-solo

<!-- fr:journal kind=discovery scope=spec id=issue-1655 created=2026-12-20T15:44:44+00:00 input=true -->
### issue-1655 · discovery · S3: every flow is a workflow — fr-debugging and ad-hoc flows as manifests, steps declare stations, staffing: solo

Part of the event-driven, à la carte epic (#1652). Depends on: S1, S2.

- fr-debugging and the other ad-hoc flows become workflow manifests.
- Every step declares the station (agent role) that does it.
- A step boundary is a commit, pushed according to the mode.
- `staffing: solo` — one session drives the cursor and runs each step's declared agent as a subagent — formalises what fr-goal does today and stays the default.

Proposed decision for S3/S4: no coordinating Station per workflow. A workflow is coordinated mechanically by its cursor and the Router; its exceptions escalate to the Orchestrator (one per space), with an optional `coordinator:` opt-in for workflows outside software. A wave can itself be a workflow under this model. Reasoning and evidence: https://github.com/derio-net/super-fr/issues/1730#issuecomment-7220757858

Start design independently of #1189. A minimal `fr-debugging` manifest already exists; generalize roles, durable step commits and solo staffing instead of rebuilding that cursor. Integrate against #1952 / #2080 after the lifecycle stabilizes: `ops-pre` holds merge, `ops-post` instances have independent evidence and all required instances must finish. Honor quiet/stealth artifact placement. Resolve the planless case with #1866 and step-level CI proof with #1748. This contract feeds #1656 and #1659.

<!-- fr:journal kind=discovery scope=spec id=earlier-design created=2026-12-20T15:44:44+00:00 -->
### earlier-design · discovery · Earlier S3 decisions are design input, not evidence for this run

The earlier S3 journal's scope, solo, continuity, follow-up and publication decisions cover delivery and standalone spec, plan and review only. A single driver runs skill work and named children, with independent review. An optional justified coordinator is the same driver; every standalone stop carries a handoff. Use one typed run declaration, pre-delivery tester proof and split ops gates. Publish each repo boundary under policy and recommend quiet for low CI cost. No Router, setup, maintenance, new CI lane or extra plan. The split lifecycle and quiet dispatch pins have since landed. The new legacy admission exception is the subject of question 1.

<!-- fr:journal kind=decision scope=spec id=legacy-delivered created=2026-12-20T15:44:44+00:00 decided_by=operator -->
### legacy-delivered · decision · Retain the verified exception only for already-delivered legacy debug batches

Keep the existing narrowly verified exception for already-delivered debug batches. Require a reviewed declaration before unfinished fixes deliver.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-12-20T15:44:44+00:00 decided_by=operator -->
### verification · decision · Candidate scenarios and four pre-merge client walks

Keep candidate scenarios plus operator-led client-live walks on Claude Code, OpenCode, Hermes and omp before merge. No post-merge hold.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-20T15:44:44+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Roles and placement evidence confer no additional authority

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-20T15:44:44+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Failed publication and unreadable obligations cannot advance work

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-20T15:44:44+00:00 lens=simplicity step=brainstorm -->
### lens-simplicity-1 · lens · Keep one cursor and reuse lifecycle owners
