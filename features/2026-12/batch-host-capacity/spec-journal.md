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
