# Plan: claims, locks and debt writes behave

One phase. The two pure changes go first (redaction, the bot's logins), then the lock helper,
then the claim policy, then the adopt gate, and last the trusted accounts, which reach the most
files. Pages, the fragment and the quality gate close it.

`triage_batch_cmd.py` is two lines under its budget and `batch_dispatch.py` eighteen under its
limit: the policy choice belongs in `claim_sync`, and those two modules only pass a value.

The batches `driver-fixes` and `triage-board-fixes` of this wave change files beside these
(`collect.py`, `wave_driver_snapshot.py`). Whichever lands second merges.

In the container, run pytest with `-n 2` at most and one run at a time. CI is the suite evidence.
