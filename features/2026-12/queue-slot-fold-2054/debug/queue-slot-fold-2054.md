<!-- fr:journal-schema=6 -->
# Journal: 2026-12-queue-slot-fold-2054--queue-slot-fold-2054

<!-- fr:journal kind=hypothesis scope=debug id=slot-identity created=2026-12-17T17:44:11+00:00 -->
### slot-identity · hypothesis · A push names a slot, not the candidates in it

Part of #1934. For #2054, trace a cumulative queue build through a detached Actions checkout. A push has no pull_request.head and the queue record is not a trusted part of that checkout. Expect the quiet reader to miss a stale amendment from an earlier contributor even when the last PR has no artifacts.

<!-- fr:journal kind=repro scope=debug id=unknown-slot created=2026-12-17T17:46:18+00:00 -->
### unknown-slot · repro · Missing slot identity silently selects merged rows

In a temporary git repository, set CI=true, GITHUB_WORKSPACE to its root, GITHUB_EVENT_NAME=push and GITHUB_EVENT_PATH to JSON with ref refs/heads/fr-queue/demo/slot-2 and after equal to HEAD, with GITHUB_REF and GITHUB_SHA matching. ci_pull_request_head returned None instead of refusing the unmarked commit.

<!-- fr:journal kind=root-cause scope=debug id=missing-entries created=2026-12-17T17:46:33+00:00 -->
### missing-entries · root-cause · Quiet CI only identifies one pull request from its event

The push event has no pull_request. Slot numbers do not encode the entries, the merge subject omits fork provenance and squash/rebase do not preserve the branch. A release can be one commit above the last combination. The reader selects no pending fragments, so branch_refusals cannot detect stale bases. The independent matrix job is not part of ci-ok.
