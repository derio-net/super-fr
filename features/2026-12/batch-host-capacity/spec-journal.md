<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-host-capacity

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-23T06:13:21+00:00 input=true -->
### brief · discovery · Operator brief

Batch `host-capacity` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Only #2187. Operator decisions are recorded on #1656; do not ask them again. Start now. New files only.

super-fr#2187, S4-C: one capacity ledger per host. Part of #1656. Needs nothing else.

Outcome. One count of agent sessions per host. Two callers cannot take the same last slot, and the longest waiter goes first.

- A `HostCapacity` port with one file adapter under `~/.cache/fr/host/`, under the verified file lock. A slot is reserved before launch and tied to the session's identity.
- A reservation ends only when the runner reports the session absent. "Cannot tell" keeps the slot.
- Load from the OS average, memory from the OS. An unreadable sample falls back to slots alone and says so.
- Include the container runtime's own limits. On 2026-12-22 five workers shared a 2-CPU, 2 GiB container VM on a 12-core, 64 GB host, and nothing reported it.
- `fr hosts capacity` shows holders and waiters.

The wave driver is not wired here. New files only; no edits in `fr/triage`.

<!-- fr:journal kind=decision scope=spec id=q-default-slots created=2026-12-23T06:13:21+00:00 decided_by=operator -->
### q-default-slots · decision · Without a configured number a host has half its CPUs as slots, at least 1

Question 1. S4-A puts the number in ~/.config/fr/hosts.yaml. Spec R5.

<!-- fr:journal kind=decision scope=spec id=q-busy created=2026-12-23T06:13:21+00:00 decided_by=operator -->
### q-busy · decision · A new session waits while the 5-minute load is above 1.5 per CPU or under 15% of memory is available

Question 2: the operator chose the stricter option over the recommended 2 per CPU and 10%. Running sessions are never touched. Spec R6.

<!-- fr:journal kind=decision scope=spec id=q-container created=2026-12-23T06:13:21+00:00 decided_by=operator -->
### q-container · decision · The container VM limits container sessions: one per CPU and per GiB, at least 1

Question 3. The operator was told that the present 2-CPU, 1.9 GiB VM then allows one at a time once S4-E uses the ledger. Spec R7.

<!-- fr:journal kind=decision scope=spec id=q-stuck-slot created=2026-12-23T06:13:21+00:00 decided_by=operator -->
### q-stuck-slot · decision · A stuck slot is freed by fr hosts release <session> --yes, and fr detects, diagnoses and proposes it

Question 4, free text: `use fr hosts release <session> --yes but fr should be able to detect, diagnose and propose it`. fr never releases by itself. Spec R10.

<!-- fr:journal kind=decision scope=spec id=q-verification created=2026-12-23T06:13:21+00:00 decided_by=operator -->
### q-verification · decision · Strategy candidate for every row, gate developer

Question 5. Nothing is left for after the merge. Spec Verification.

<!-- fr:journal kind=decision scope=spec id=d-shape-light created=2026-12-23T06:13:21+00:00 decided_by=operator -->
### d-shape-light · decision · The run takes the light shape

The ledger and its two commands are one reviewable ask, so the plan has one agentic phase.

<!-- fr:journal kind=decision scope=spec id=d-existing-files created=2026-12-23T06:13:21+00:00 decided_by=operator -->
### d-existing-files · decision · New files, plus only the registrations a new command needs

cli.py, the read-only command list, the import tripwire's soft points, conftest's cache sandbox and the generated tables. Nothing in fr/triage or fr/isolation.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-23T06:22:01+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The herdr-core place is read from HC_TERMINAL_SOCKET, which nothing in fr sets or reads

fr names an hc server by its core id, and an unset variable would make every place equal, so an absent from another core would free a live session's slot. Two spellings of one herdr socket would read as two servers.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-23T06:22:01+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · Silence caused by where the asker runs counts toward R10, and release --yes then frees a live session's slot

A plain terminal, another server or an fr without the runner gives silence although the session works; the spec proposed a release for it, and release asked from the same wrong place.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-23T06:22:01+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A held answer never settles, so a failed launch cannot be started again on a host with free slots

reserve asked the runners only for want of a slot.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-23T06:22:01+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The 15-minute lapse can free a slot during a slow launch, and the late launch_over then raises

The session then runs without a slot and the host is overfilled.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-23T06:22:01+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The plan edits existing files that the spec's Design shape does not name

target: plan
The plan edits files the Design shape does not name (placement/modes.py, the scenario registration and fixture, the rule and AGENTS.md).

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-23T06:22:01+00:00 -->
### spec-plan-review-1 · review · independent review of spec and plan: 5 findings

findings: s1, s2, s3, s4, s5, all in scope. Verified against the code: file_lock, write_text_atomic, load_runner, the session protocols, both herdr runners, xdg_config_home, StrictLoader, the read-only command lists, the soft points and the test sandboxes.

<!-- fr:journal kind=decision scope=spec id=d-spec-over-plan created=2026-12-23T06:22:01+00:00 -->
### d-spec-over-plan · decision · Two test statements of the plan are superseded by the reviewed spec

P1.T4.S1: a late launch_over records the slot again instead of raising (R3), and `held` settles (R2). P1.T3.S1 and P1.T5.S1: three silences instead of can-never-answer, and a missing runner alone no longer proposes a release (R10).

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-23T06:22:01+00:00 lens=errors step=spec-plan-review -->
### lens-errors-1 · lens · Every runner answer and failure is mapped to keeping or freeing a slot; the mapping needs one consistent rule

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-23T06:22:01+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The herdr-core place is read from HC_TERMINAL_SOCKET, which nothing in fr sets or reads

The variable is hc's own: this host's hc terminal carries it, one path per core, and the herdr-core-runner spec lists it beside HC_TERMINAL_ID. The valid part is fixed: paths are resolved, and an unknown place on either side never counts as the same, so an unset variable frees nothing. No runner package is edited.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-23T06:22:01+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: Silence caused by where the asker runs counts toward R10, and release --yes then frees a live session's slot

R10 now separates three silences. `elsewhere` proposes nothing, does not count toward the hour and makes `release` refuse. `server-gone` is read from the holder's own socket, which is the case the operator described (its server was removed).

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-23T06:22:01+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A held answer never settles, so a failed launch cannot be started again on a host with free slots

R2 and the port: `held` settles and decides once more, like `wait` for want of a slot.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-23T06:22:01+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The 15-minute lapse can free a slot during a slow launch, and the late launch_over then raises

R3 and the port: the time counts from when the asking began, and a late launch_over gets its slot back, above the limit if need be, and says so.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-23T06:22:01+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The plan edits existing files that the spec's Design shape does not name

They are registrations a new command needs, so the Design shape now names them. The plan stays as it is.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-23T06:22:21+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  host-capacity-command: developer
  host-capacity-limits: developer
  host-capacity-one-count: developer
  host-capacity-slot-until-gone: developer
row_kinds:
  host-capacity-command: candidate
  host-capacity-limits: candidate
  host-capacity-one-count: candidate
  host-capacity-slot-until-gone: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-24T11:20:10+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: every requirement is proven by CI and the candidate walk before merge; no row needs a released build.

Reason: the step declares nothing to walk (recorded at deliver, R10)
