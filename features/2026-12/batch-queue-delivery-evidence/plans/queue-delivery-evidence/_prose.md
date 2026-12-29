# Queue delivery evidence

One phase. The worker's relaxed rule and the driver's hold are one contract: shipping the first
without the second would leave relaxed evidence admitted after the forge stops enforcing the queue.

Build order: the `ci-ok` notice first, so this PR's own CI shows it; then the forge reads and the
enforcement answer; then the evidence rule; then reuse and recovery; then admission; then words.
The current-base path stays as it is. Its existing tests are the guard and are not edited.

Read before starting: `run/ci_evidence.py`, `run/evidence/suite.py`, `run/proof_recovery.py`,
`triage/queue_trust.py`, `triage/readiness.py`, `triage/wave_driver_queue.py`, `config/protection.py`.
