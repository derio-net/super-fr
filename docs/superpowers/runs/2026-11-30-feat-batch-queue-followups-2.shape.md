```text
packages/fr/src/fr/
  triage/checkouts.py        + default_clone: single-repo scope → working dir's clone when origin matches (R1, R2)
                               a toplevel or origin git refused to read → git's reason in the refusal
                             + quiet_toplevel
                             ~ checkout_map: dict[str, Path], never None
  triage/wave_driver_reach.py ~ policy / cursor / path_of read the resolved clone (R1, R3)
  triage/wave_overlap.py     ~ repo names compared case-blind (R11)
  triage/queue_exec.py       + settled_read_back: 3 reads, 2 s apart, through QueuePorts.sleep (R4)
                             ~ gate: reads the last landing back every pass, any phase, until merged;
                               nothing to land → a Need with the forge-side remedy (R4)
                             + merge_ref_prover (peers on the head branch; a failed read reported once),
                               head_peers, read_proven_slots(trust_merge_ref=), record_trusted (R8–R10)
                             ~ read_slots(prove=) → (verdicts, needs, new proofs); proven every pass,
                               a queue_trusted event alone never green; no late-check Need for a proven slot
  triage/queue_trust.py      + Proof, trust_since, merge_ref_proof — pure witness:
                               pull_request run listing only #n, against the default branch,
                               created ≥ max(T, merge-ref commit date) ∧ #n alone on its head branch
                               ∧ main == parent ∧ merge ref parents (parent, head) ∧ tree == combination
  triage/wave_queue.py       ~ _plan_releasing: immediate Need when queue.release is unstated (R6)
                             ~ QueueConfig.trust_merge_ref (R8e)
  triage/wave_driver_queue.py ~ the prover only under queue.trust_merge_ref; failures said once (R8e, R9)
  triage/check.py            + "queue release unstated" set (R7)
  triage/model.py            ~ QueueBlock.release optional, + trust_merge_ref (default false), FACTS_SCHEMA 23 (R5, R8e)
                             + QueueTrustedEvent, JUDGEMENTS_SCHEMA 16 (R10)
  triage/operation_lock.py   + state_write_lock / driver_state_lock / pass_state_lock (R12, R13)
                               key = st_dev:st_ino of the state dir, file in $FR_TRIAGE_LOCK_DIR
                               held → wait (600 s) · unenforced/unconfirmed → refuse or transient
                               lock root unopenable → unenforced · holder note unwritable → unconfirmed
  file_lock.py               + FileLockHeld, FileLockUnconfirmed (typed contention / probe failure;
                               probe exit 0 → unenforced, any other but 3 → unconfirmed)
  triage/gitseam.py          + Checkout.committed_at, NotAClone (Checkout.at keeps git's other refusals)
  real_ghrestclient.py       ~ commit_checks records carry run_created_at, run_prs, run_pr_bases
  commands/triage_cmd.py     ~ end push: a state-lock failure says the work is done and `state push` sends it
  commands/triage_batch_cmd.py   ~ build_driver resolves the default clone; one_pass and batch merge hold the lock under --yes
  commands/triage_drive_cmd.py   ~ cloud drive pass, renewals, drive record hold the lock
  commands/triage_state_cmd.py   ~ state import --wait: lock, then fetch, import, push
.fr/triage.yaml              ~ queue.trust_merge_ref: true (ci.yml tests the merge commit) (R8e)
```

```text
driver pass under --yes                      fr triage state import
  drive.lock ─▶ state-write lock ◀── waits ──  state-write lock (≤ --wait s)
     lease → run_pass → save_pass               fetch → import → push
  release                                      timeout → exit 2, nothing changed
```
