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
