<!-- fr:journal-schema=5 -->
# Journal: 2026-12-09-quiet-cutover

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-12T18:19:32+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: After the cut-over op: the default branch holds no file below `docs/superpowers/`, `docs/fr/`, `docs/acceptance/`, `docs/triage/` or `.changes/`; `fr acceptance status` and `fr debt` report the same rows and counts as before the move; on `fr`, the epic `metadata-off-product-branch` is in the epic root with its journal, every archived feature is at live paths and closed out, `fr validate artifacts` skips those features, and the README is at the top of the branch; each in-flight branch that carried artifacts was carried by `migrate-branch` or closed.

Evidence: cutover-live: main af0bc6191 has no fr artifacts; move-to-quiet and land-removal checks passed; leftover branches closed

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-2 created=2026-12-12T18:28:01+00:00 -->
### test-plan-step-2 · discovery · Test Plan step 2: ran

Step: A configuration change is proposed with fr, opened by the app, approved by the operator and merged; the next `fr verification walk` runs the new `candidate-install`.

Evidence: config-change-by-app: PR 1999 proposed with fr, opened by the app, approved and merged by the operator (0963b34e8917); fr verification walk then passed with that candidate-install, log 20261212T152041Z
