<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption

<!-- fr:journal kind=decision scope=plan id=p1-session-bare created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-session-bare · decision · A grant records the Cloud session id without its cse_/session_ prefix (phase 1)

`grant.session_of` reads CLAUDE_CODE_REMOTE_SESSION_ID only when CLAUDE_CODE_REMOTE=true and drops
either prefix, so the request (and so the grant) names the bare id; `same_session` drops both
prefixes on each side, so the operator may type `--session cse_x` or `session_x`.

<!-- fr:journal kind=decision scope=plan id=p1-canonical-text created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-canonical-text · decision · The signature is verified over the text as received, and that text must also be canonical (phase 1)

ssh-keygen verifies the exact bytes received (a re-ordered or re-spaced text with the old signature
fails), and `Grant.parse` additionally refuses any text that is not the sorted, compact form of its own
fields, so one grant has one text. Both are tested.

<!-- fr:journal kind=decision scope=plan id=p1-drift created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-drift · decision · A detached HEAD is not branch drift; ancestry is still judged, and "cannot tell" is drift (phase 1)

As for a worktree workspace (R8 "treated as in a worktree workspace"), a detached HEAD (a rebase in
progress) is not branch drift. HEAD must still descend from the assigned revision; when fr cannot tell
(the commit is absent), that is drift with a named reason, never a pass. `up` deepens a shallow clone
once (`git fetch --unshallow`) before judging.

<!-- fr:journal kind=decision scope=plan id=p1-mode-holds created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-mode-holds · decision · marker_mode_holds answers authority and drift for a granted marker (phase 1)

No Python caller needs the shell guard's split (which keeps a drifted shell open), so
`marker.marker_mode_holds` returns `granted.held_problem` (authority, then drift) and
`valid_workspace` and `fr run start` refuse on drift through it. `grant.authority` and `grant.drift`
stay separate functions for phase 2's guards.

<!-- fr:journal kind=decision scope=plan id=p1-r14-seam created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-r14-seam · decision · The R14 refusal is granted.require_grant, called by `up` and by `fr run start` (phase 1)

`isolation_cmd._up_target` and `run.workspace.ensure_run_workspace` call it before any target is
asked to create a workspace; the `_target` and `_select_target` seams keep their one-argument shape
(existing tests monkeypatch them). It is skipped outside a Cloud session and where a preparer's
external marker adopts the checkout (R16).

<!-- fr:journal kind=decision scope=plan id=p1-signer-placement created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-signer-placement · decision · The signer reader judges the placement from the marker and the fetched switch, not outside_repo (phase 1)

`outside_repo` refuses when a state record says quiet but the marker is gone, which is exactly a
worker whose marker was deleted and whose grant should adopt it again (R12). `grant_signers._placement`
reads `stealth` from the marker and quiet/repo from the fetched switch.

<!-- fr:journal kind=discovery scope=plan id=p1-quiet-fragment created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-quiet-fragment · discovery · Under quiet the change fragment lives on `fr`, not in `.changes/` (phase 1)

scripts/check-change-fragment.py refuses a `.changes/` fragment here and asks for the feature root's
`change.yaml` on `fr`. `fr change add` pushes `fr`, a network write this step may not make, so the
fragment (bump minor) was written to features/2026-12/batch-cloud-worker-adoption/change.yaml and
committed locally on the `fr` checkout (960667a2ed), not pushed. The plan's `.changes/` file was not
kept. The check passes once `fr` is pushed.

<!-- fr:journal kind=discovery scope=plan id=p1-loopback-server created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-loopback-server · discovery · The loopback proxy form is exercised through a local git http-backend (phase 1)

tests/scenarios/fixtures/cloud-grant/git-http.py serves http://127.0.0.1:<port>/git/<owner>/<name>
with smart HTTP, so cloud-grant-adopt.sh walks the whole adoption through that origin form as well as
through a github.com-spelled origin served by a local ssh. The real Cloud proxy's shape is still
unmeasured; the live walk records it.

<!-- fr:journal kind=discovery scope=plan id=p1-gc-order created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-gc-order · discovery · The worktree gc sweep classifies a granted record before any PR lookup (phase 1)

`gc._gc_one` returns the granted verdict before `_pr_from`, so a sweep never asks a forge about a
Cloud worker's checkout; external records keep their existing order (R16), and both share `_adopted`.

<!-- fr:journal kind=finding scope=plan id=p1-docs-stale created=2026-12-28T01:48:13+00:00 phase=2 state=open review_scope=in -->
### p1-docs-stale · finding [open] (reviewer: in scope) · fr docs check reports three pages stale for this branch (phase 2)

`fr docs check --base origin/main` names docs/explainers/fr-isolation.md (phase 2 edits it),
docs/explainers/fr-audit.md (covers usage/capture.py) and docs/reference/workflow-shapes.md (covers
run/workspace.py). Phase 1's file list holds none of them; each needs an edit or a
`.docs-reviews/feat-batch-cloud-worker-adoption.yaml` stamp before deliver.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-28T01:48:13+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

grant.py was written as the closed values, the two encodings and the two-part check; the one later cleanup (repo_of over urlsplit for a bracketed loopback host) came with Task 2, and nothing was left duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-28T01:48:13+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

grant_signers.py reuses trust.origin, trust.GithubRules, trust._branch, protection.branch_protection, branchrefs.run_network and space.rel; the only new code is the loopback rule and the strict line reader, with no second copy to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-28T01:48:13+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

isolation_grant_cmd.py is wiring over grant.request_for/request_text, TtyPrompt and strip_control; the request text is shared with the R14 refusal in granted.py, so there was nothing to merge
