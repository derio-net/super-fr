<!-- fr:journal-schema=6 -->
# Journal: 2026-12-queue-slot-fold-2054--queue-slot-fold-2054

<!-- fr:journal kind=hypothesis scope=debug id=slot-identity created=2026-12-17T17:44:11+00:00 -->
### slot-identity · hypothesis · A push names a slot, not the candidates in it

Part of #1934. For #2054, trace a cumulative queue build through a detached Actions checkout. A push has no pull_request.head and the queue record is not a trusted part of that checkout. Expect the quiet reader to miss a stale amendment from an earlier contributor even when the last PR has no artifacts.
