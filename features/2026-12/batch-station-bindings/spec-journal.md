<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-station-bindings

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-23T05:35:24+00:00 input=true -->
### brief · discovery · Operator brief: derio-net/super-fr#2185

S4-A: stations, host bindings and fr hosts check

Part of #1656, which records the operator decisions. Needs nothing else.

**Outcome.** A repo states which stations it has and which access each needs. A host states who staffs them. `fr hosts check` names every binding or fallback that cannot work, before anything starts.

- Repo: `.fr/stations.yaml` with `requires:`, `profile:` and `limit:` per station, and shipped defaults for the five roles in use. It selects access, so it is guarded configuration: on an unprotected configuration branch fr uses the shipped file.
- Host: `~/.config/fr/hosts.yaml`, outside every repo, with bindings (runner, harness, model), what each provides, the profiles this host can enter, fallbacks, slots and served spaces.
- The check refuses an unknown station, a missing capability, a runner without `SessionMessenger`, a profile the host cannot enter, and a dead model. A model that cannot be probed says `unprobed`, never ok.
- A profile's `reach:` is declared and checked for form here. The live probe belongs to the Router.

Build the reader on the fix for #2010. Read profiles through the existing reader; no edits in `fr/isolation`, `fr/triage` or the queue.

Batch note: operator decisions are recorded on #1656; do not ask them again. pytest -n 2 at most, one run at a time; CI is the suite evidence. Keep docs stamps minimal. Leave the PR draft; never approve or merge.

<!-- fr:journal kind=decision scope=spec id=q-station-merge created=2026-12-23T05:35:24+00:00 decided_by=operator -->
### q-station-merge · decision · A repo's entry replaces the shipped station of the same name; the others stay

Round 1, question 1. Per station, not whole file. Spec R2.

<!-- fr:journal kind=decision scope=spec id=q-reach-form created=2026-12-23T05:35:24+00:00 decided_by=operator -->
### q-reach-form · decision · reach: is a list of host:port, no wildcards

Round 1, question 2. Each entry must name something one bounded connect can test. Spec R8.

<!-- fr:journal kind=decision scope=spec id=q-base-2010 created=2026-12-23T05:35:24+00:00 decided_by=operator -->
### q-base-2010 · decision · Write now, merge main once PR #2196 has landed, before deliver

Round 1, question 3. This PR does not carry #2196's commits. If #2196 has not landed by then, stop at a draft and say so. Spec Design, guarded read.

<!-- fr:journal kind=decision scope=spec id=q-verification created=2026-12-23T05:35:24+00:00 decided_by=operator -->
### q-verification · decision · Strategy candidate, gate developer

Round 1, question 4. Every behaviour is observable in fixture repos with the installed candidate; nothing is held after merge. Spec Verification.
