# Plan: a gate is judged by the evidence of the commit that landed

Two phases, one per issue. Phase 1 (super-fr#1954) finds the commit a PR landed with, keeps it, and
makes the ledger read the delivered files there. Phase 2 (super-fr#1885) takes out the evidence that
commit already holds. The spec holds where the plan and it differ; its Tests section lists the cases.

The parts go from pure to wired: the push log, the baseline and its record, the ledger, the two
routes, the pages. `triage/batch_drive.py` is at its line budget, so nothing is added there.

The other batch of this wave, `session-evidence`, changes files beside these. Whichever lands second
merges `origin/main`; nobody rebases or force-pushes.

Run pytest with `-n 4` at most and one run at a time. CI is the suite evidence.
