<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-release-app-hardening-2

<!-- fr:journal kind=discovery scope=plan id=p1-public-repo-permission-read created=2026-11-29T20:15:16+00:00 phase=1 -->
### p1-public-repo-permission-read · discovery · On a public repo, collaborators/<login>/permission answers read for any non-collaborator (phase 1)

Captured 2026-11-29 (tests/fixtures/github_rest/repo_collaborators_octocat_permission.json):
GitHub returns `{"permission": "read"}` for an account that is no collaborator of a public
repo, and a 404 "is not a user" only for a login that does not exist (read as `none`).
The trust rule treats both as less than write, so the difference changes no verdict.

<!-- fr:journal kind=decision scope=plan id=p1-preapprove-checks-own-login created=2026-11-29T20:15:16+00:00 phase=1 -->
### p1-preapprove-checks-own-login · decision · --preapproved checks fr's own login (viewer_login) before adding approved-fr (phase 1)

The preapproval path records its approval before it adds the label, so the settle that
follows finds a live approval and never reads the adder. To keep R1 true for a label fr
adds itself (spec §A: it "passes the same check"), `_preapprove` judges the login fr acts
as with `label_trust.self_trusted` before it comments, records or labels; an untrusted or
unread login reports once and leaves the PR unapproved.

<!-- fr:journal kind=decision scope=plan id=p1-module-budget-8340 created=2026-11-29T20:15:16+00:00 phase=1 -->
### p1-module-budget-8340 · decision · triage_batch_cmd.py budget 8320 -> 8340 for the per-pass TrustReader wiring (phase 1)

The driver holds one TrustReader per repo per pass (`_Driver.trust`, reset in run_pass)
and passes it into the four settle calls and the release-marker read; the rule itself is
fr/triage/label_trust.py. The module went 8318 -> 8330 lines, so the budget moved with a
comment in tests/unit/test_tripwire_module_budget.py.

<!-- fr:journal kind=discovery scope=plan id=p1-fast-tier-not-completed created=2026-11-29T20:15:16+00:00 phase=1 -->
### p1-fast-tier-not-completed · discovery · The fast tier selects 13,280 tests here and could not finish on the loaded host (phase 1)

`pytest --fr-scope origin/main -n 2` selects 13,280 of 21,443 tests for this phase
(`tests/unit/fakes.py`, `fr/ghclient.py` and `fr/triage/approval.py` are imported by most of
the suite). On a host at load 12-14 of 12 CPUs it ran about 30 tests a minute, so it was
stopped at 552 tests; its two failures (tests/integration/test_queue_gate_labels_cmd.py,
marker comments with no author) were fixed. In its place: every touched and neighbouring
unit file (1,226 + 670 passed), the queue integration files (76 passed) and the four
scenarios that drive the fake `gh` (merge-train-label-gate, -red-recovery, -queue,
batch-merge-skip-held: 4 passed). CI is this repo's suite evidence (`tests: ci`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-29T20:15:16+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

label_adder is one loop with one comparison; nothing to extract or rename

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-29T20:15:16+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

both clients share the record projection and the permission read through ghclient.label_event_records/permission_of from the start, so no duplication was left

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-11-29T20:15:16+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the trust check is one helper (approval._untrusted_label) shared by the three settle paths and the marker writer by marker_writer; the call sites only pass the pass's reader

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-29T20:15:16+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

docs and the record only; no code to clean
