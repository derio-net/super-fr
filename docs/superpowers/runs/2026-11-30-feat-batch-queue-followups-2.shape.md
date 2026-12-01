```text
packages/fr/src/fr/
  triage/checkouts.py        + default_clone: single-repo scope → working dir's clone when origin matches (R1, R2)
                             ~ checkout_map: dict[str, Path], never None
  triage/wave_driver_reach.py ~ policy / cursor / path_of read the resolved clone (R1, R3)
  triage/wave_overlap.py     ~ repo names compared case-blind (R11)
  triage/queue_exec.py       + settled_read_back: 3 reads, 2 s apart, through QueuePorts.sleep (R4)
                             + merge_ref_prover, read_proven_slots, record_trusted (R8–R10)
                             ~ read_slots(prove=) → (verdicts, needs, proofs); no late-check Need for a trusted slot
  triage/queue_trust.py      + Proof, trust_since, merge_ref_proof — pure witness:
                               pull_request run listing only #n, created ≥ max(T, merge-ref commit date)
                               ∧ main == parent ∧ merge ref parents (parent, head) ∧ tree == combination
  triage/wave_queue.py       ~ _plan_releasing: immediate Need when queue.release is unstated (R6)
  triage/check.py            + "queue release unstated" set (R7)
  triage/model.py            ~ QueueBlock.release optional, FACTS_SCHEMA 23 (R5)
                             + QueueTrustedEvent, JUDGEMENTS_SCHEMA 16 (R10)
  triage/operation_lock.py   + state_write_lock / driver_state_lock / pass_state_lock (R12, R13)
                               key = st_dev:st_ino of the state dir, file in $FR_TRIAGE_LOCK_DIR
                               held → wait (600 s) · unenforced/unconfirmed → refuse or transient
  file_lock.py               + FileLockHeld, FileLockUnconfirmed (typed contention / probe failure)
  triage/gitseam.py          + Checkout.committed_at
  real_ghrestclient.py       ~ commit_checks records carry run_created_at, run_prs
  commands/triage_batch_cmd.py   ~ build_driver resolves the default clone; one_pass and batch merge hold the lock under --yes
  commands/triage_drive_cmd.py   ~ cloud drive pass, renewals, drive record hold the lock
  commands/triage_state_cmd.py   ~ state import --wait: lock, then fetch, import, push
```

```text
driver pass under --yes                      fr triage state import
  drive.lock ─▶ state-write lock ◀── waits ──  state-write lock (≤ --wait s)
     lease → run_pass → save_pass               fetch → import → push
  release                                      timeout → exit 2, nothing changed
```
