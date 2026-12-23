<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-ready-tickets

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-23T08:34:33+00:00 input=true -->
### brief · discovery · Operator brief

Batch `ready-tickets` of derio-net/super-fr: 1 issue, delivered as ONE pull request. S4-B: list ready tickets from any placement.
Only #2186, after #2174 lands because it edits the same ticket inputs. Operator decisions are recorded on #1656; do not ask them again. Read #1656, its design journal and the issue first. The container VM has 2 CPUs and 2 GiB: pytest -n 2 at most, one run at a time; CI is the suite evidence. New sessions on Opus only. Keep docs stamps minimal. Leave the PR draft; never approve or merge.

super-fr#2186, S4-B: list the ready tickets of every live run from any placement, read only. Part of #1656, which records the operator decisions. Needs nothing else.

Outcome. From the base clone, one command lists each live run's next ticket, its station, whether it can start here or elsewhere, and the exact reason when it cannot. It writes nothing.

- `decide` takes its inputs from a source: the checkout, as today, or a commit of the placement and product refs. One decision, two readers.
- Share the rule for "live, claimed, not merged" with quiet plan discovery. No second scanner. An unreadable run is named, never dropped.
- Two answers per ticket: local (this host has the workspace) and remote (state and code are published). Stealth is always local only.
- `RunSource` implements the `Source` protocol of `fr_dispatch` and reads again only when a tip moves.
- Runs on schema-1 workflows, paused runs and solo runs are listed but never offered.

Start with new modules. Edit `run/ticket_inputs.py` only after #2174 has landed. No edits in `fr/triage` or `fr/isolation`.

<!-- fr:journal kind=decision scope=spec id=q-command created=2026-12-23T08:34:33+00:00 decided_by=operator -->
### q-command · decision · The command is fr run ready

Question 1. It sits beside `fr run status`, which reads one run. Spec R1.

<!-- fr:journal kind=decision scope=spec id=q-fetch created=2026-12-23T08:34:33+00:00 decided_by=operator -->
### q-fetch · decision · The command fetches first, with --no-fetch to skip

Question 2. The operator chose this over the recommended comparison without a fetch, knowing that it moves this clone's remote-tracking refs; "it writes nothing" therefore means nothing but those refs. Spec R8, R10.

<!-- fr:journal kind=decision scope=spec id=q-delivered created=2026-12-23T08:34:33+00:00 decided_by=operator -->
### q-delivered · decision · Delivered runs that wait for their merge are counted and named in one closing line

Question 3. `--json` has them in full. Spec R9.

<!-- fr:journal kind=decision scope=spec id=q-verification created=2026-12-23T08:34:33+00:00 decided_by=operator -->
### q-verification · decision · Strategy candidate for every row, gate developer

Question 4. Nothing is left for after the merge. Spec Verification.

<!-- fr:journal kind=discovery scope=spec id=d-2174-landed created=2026-12-23T08:34:33+00:00 -->
### d-2174-landed · discovery · #2174 landed as PR #2191 before this branch was cut

The branch starts at v11.1.3, which contains it, so `run/ticket_inputs.py` may be edited.

<!-- fr:journal kind=discovery scope=spec id=d-shape-light created=2026-12-23T08:34:33+00:00 -->
### d-shape-light · discovery · The run takes the light shape

The listing, its source and the split of the decision's inputs are one reviewable ask, so the plan has one agentic phase.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-23T08:34:33+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · A run that cannot be read must be named, never dropped or read as merged, across many failing reads

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-ready-tickets--batch-ready-tickets-p1 created=2026-12-23T08:37:38+00:00 -->
### tier-2026-12-batch-ready-tickets--batch-ready-tickets-p1 · decision · tier: the phase changes the decision every solo dispatch, return and pickup relies on
