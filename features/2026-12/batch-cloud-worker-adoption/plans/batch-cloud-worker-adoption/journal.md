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

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · fr run start returns a granted checkout from its state record without checking the grant (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · R10 is bypassed when up runs from another worktree or the marker is missing or corrupt (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · The signer list at the verified tip is read through local git replace refs (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · A refused up leaves the rejected fr-config in the tracking ref that offline checks trust (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · Signer parsing splits on U+2028, U+0085, VT, FF and CR, so a comment can hide a live signer (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · The granted record is saved before the marker, so a failed marker write leaves a trusted record (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · Offline grant checks accept any host whose URL ends in the same owner/name (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · up --grant adopts a checkout whose HEAD is detached (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · A shallow clone that holds the revision as another tip is refused without deepening (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · grant sign counts stale or non-branch refs under refs/remotes/origin as origin branches (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · Under repo or stealth placement the worker is told to request a grant that can never work (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · A granted marker naming another branch than its grant is accepted (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · A tag with the branch's name breaks adoption and skips the R14 refusal (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · A corrupt marker in status, a deeply nested grant word and a missing --repo end in tracebacks (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · The checkout field can be padded to imitate other fields at the signing prompt (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · The printed operator commands do not shell-quote the branch and session (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · GrantedTarget.up skips check_slug_free and can overwrite another branch's record (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · A quiet clone without origin/fr-config is told no grant can work and gets no request (phase 1)

Raised by Phase1FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p1-r19 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r19 · finding [open] (reviewer: in scope) · One undecodable state record makes every up and fr run start end in a traceback (phase 1)

Raised by Phase1FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p1-r20 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r20 · finding [open] (reviewer: in scope) · fr run start accepts an external marker for another branch over an expired granted record (phase 1)

Raised by Phase1FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p1-r21 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r21 · finding [open] (reviewer: in scope) · A granted marker with no branch is reported as several branches and a valid grant cannot repair it (phase 1)

Raised by Phase1FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p1-r22 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r22 · finding [open] (reviewer: in scope) · A broken or old-location quiet switch is hidden, so the worker gets a useless request or is told the repo is under 'repo' (phase 1)

Raised by Phase1FixCheckB.

<!-- fr:journal kind=finding scope=plan id=p1-r23 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r23 · finding [open] (reviewer: in scope) · An old-location quiet switch is still missed when origin/fr was not fetched or with --no-fetch, so the worker is told 'repo' or gets a useless request (phase 1)

Raised by Phase1FixCheckC.

<!-- fr:journal kind=finding scope=plan id=p1-r24 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r24 · finding [open] (reviewer: in scope) · When origin has no fr-config and the new fetch of fr fails, _placement ignores the failure and reports an old-location quiet repo as 'repo' (phase 1)

Raised by Phase1FixCheckD. `_placement` in `isolation/grant_signers.py` ignores the result of the `fr` fetch and answers `repo`. Wrong advice only, when the network fails between two calls: nothing is adopted, a retry corrects it. Fix: ask `ls-remote` for both branches, and answer unknown when `fr` is listed and its fetch fails.

<!-- fr:journal kind=decision scope=plan id=p1-two-lists created=2026-12-28T16:24:45+00:00 phase=1 -->
### p1-two-lists · decision · Offline, a signer counts only when both the verified and the last fetched list name it (phase 1)

The spec's sentence "The guards read the last fetched `refs/remotes/origin/fr-config:.fr/worker-signers`" is too weak: any fetch can move that ref, so a list fr refused could be trusted offline (p1-r4). `verified` records the tip github.com confirmed in fr's own ref, `refs/fr/worker-signers`, as its last step. Offline, a signer counts only when its line is byte-equal in that list and in the last fetched one. A fetch can remove a signer at once, never add one or change its key. A missing ref, or an absent or malformed list on either side, refuses. Both refs are looked up exactly (`git show-ref --verify`), never with `rev-parse`, which falls back to a tag of the same name. Phase 2's shell guard applies this rule. This review cannot edit the spec, so this decision corrects its sentence. A process that can write the clone's own refs stays outside what a grant protects.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-28T16:24:45+00:00 phase=1 -->
### p1-review · review · Phase 1 review: 24 findings, 23 fixed and confirmed, 1 left open (phase 1)

Phase1Reviewer2289 read the phase and raised p1-r1 to p1-r17. Four fix checks by fresh reviewers followed (Phase1FixCheckA to Phase1FixCheckD); the operator allowed the fourth. They confirmed p1-r1 to p1-r23 fixed at 601336155d. p1-r24, low, was raised by the last check and is not fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: fr run start returns a granted checkout from its state record without checking the grant (phase 1)

fr run start and the workspace check require the grant to hold for a granted record. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: R10 is bypassed when up runs from another worktree or the marker is missing or corrupt (phase 1)

One helper reads the primary checkout's marker and every record; another branch is refused from anywhere in the repo. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: The signer list at the verified tip is read through local git replace refs (phase 1)

The list and the ancestry are read with --no-replace-objects, regular files only. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: A refused up leaves the rejected fr-config in the tracking ref that offline checks trust (phase 1)

Offline, a signer counts only when its identical line is in the list fr verified (refs/fr/worker-signers) and in the last fetched one; both refs are looked up exactly, so no tag stands in. See decision p1-two-lists. Fixed at 601336155d.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: Signer parsing splits on U+2028, U+0085, VT, FF and CR, so a comment can hide a live signer (phase 1)

The list is read as bytes and split on LF alone; CR, CRLF and other separators or control characters refuse the file. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: The granted record is saved before the marker, so a failed marker write leaves a trusted record (phase 1)

The marker is written whole before the record; a failure restores what was there. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: Offline grant checks accept any host whose URL ends in the same owner/name (phase 1)

The offline check uses the same strict origin rule as up. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: up --grant adopts a checkout whose HEAD is detached (phase 1)

up refuses a detached HEAD; an adopted checkout tolerates one. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: A shallow clone that holds the revision as another tip is refused without deepening (phase 1)

A shallow clone deepens once whenever the ancestry is not proven. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: grant sign counts stale or non-branch refs under refs/remotes/origin as origin branches (phase 1)

sign fetches the origin's branches into a private namespace and tests containment there. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: Under repo or stealth placement the worker is told to request a grant that can never work (phase 1)

Where no grant can work, up and grant request give that reason and print no request. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: A granted marker naming another branch than its grant is accepted (phase 1)

The marker's branch must be the grant's. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: A tag with the branch's name breaks adoption and skips the R14 refusal (phase 1)

The branch is read from the full ref. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: A corrupt marker in status, a deeply nested grant word and a missing --repo end in tracebacks (phase 1)

Bad markers, oversized or nested grant words and a missing --repo refuse with a message. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: The checkout field can be padded to imitate other fields at the signing prompt (phase 1)

Request fields are strict and the prompt escapes what it shows. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: The printed operator commands do not shell-quote the branch and session (phase 1)

The branch and the session are shell-quoted in the printed commands. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: GrantedTarget.up skips check_slug_free and can overwrite another branch's record (phase 1)

Adoption checks that the state file is free for this branch. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r18 -->
### p1-r18-resolved · finding [fixed] · resolves p1-r18: A quiet clone without origin/fr-config is told no grant can work and gets no request (phase 1)

A missing fr-config ref is fetched; an unknown placement still prints the request. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r19-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r19 -->
### p1-r19-resolved · finding [fixed] · resolves p1-r19: One undecodable state record makes every up and fr run start end in a traceback (phase 1)

An undecodable record is skipped with a warning that names a possible adoption. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r20-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r20 -->
### p1-r20-resolved · finding [fixed] · resolves p1-r20: fr run start accepts an external marker for another branch over an expired granted record (phase 1)

Only a granted marker serves a granted record. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r21-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r21 -->
### p1-r21-resolved · finding [fixed] · resolves p1-r21: A granted marker with no branch is reported as several branches and a valid grant cannot repair it (phase 1)

A marker with no usable branch is repaired by a valid grant. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r22-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r22 -->
### p1-r22-resolved · finding [fixed] · resolves p1-r22: A broken or old-location quiet switch is hidden, so the worker gets a useless request or is told the repo is under 'repo' (phase 1)

A switch fr cannot read refuses with its own reason. Fixed at 8f10edfa08.

<!-- fr:journal kind=finding scope=plan id=p1-r23-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r23 -->
### p1-r23-resolved · finding [fixed] · resolves p1-r23: An old-location quiet switch is still missed when origin/fr was not fetched or with --no-fetch, so the worker is told 'repo' or gets a useless request (phase 1)

The fr branch is fetched when origin has no fr-config, and a local old-location switch is named under --no-fetch. Fixed at 601336155d.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-cloud-worker-adoption-0ad27bfc2b08 created=2026-12-28T16:24:46+00:00 phase=1 decided_by=operator -->
### review-rounds-feat-batch-cloud-worker-adoption-0ad27bfc2b08 · decision · the operator marks 1 open finding(s) as follow-ups (phase 1)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p1-r24

<!-- fr:journal kind=finding scope=plan id=p1-r24-resolved created=2026-12-28T16:24:46+00:00 phase=1 state=open resolves=p1-r24 out_of_scope=true answered_by=operator -->
### p1-r24-resolved · finding [out-of-scope] · resolves p1-r24: When origin has no fr-config and the new fetch of fr fails, _placement ignores the failure and reports an old-location quiet repo as 'repo' (phase 1)

A known open defect: the operator's answer to review-rounds-feat-batch-cloud-worker-adoption-0ad27bfc2b08.

<!-- fr:journal kind=decision scope=plan id=p2-shell-python-helper created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-shell-python-helper · decision · The shell guard checks a grant with git and ssh-keygen in the shell and the rest in the resolved python3 (phase 2)

`_fr_grant_check` (plugins/super-fr/hooks/lib/fr-isolation-decision.sh) runs git (refs looked
up with `show-ref --verify --hash`, lists read by commit id with `--no-replace-objects`, a
regular file only, bytes into a private `mktemp -d` directory removed by an EXIT trap) and
`ssh-keygen -Y verify` through the library's resolvers (`FR_SSH_KEYGEN_CANDIDATES` is new).
The checks git cannot answer (the grant's canonical text and fields, SHAPE read as bytes,
the two-list intersection, the namespace, life, session, origin rule, checkout, linked,
branch drift) run in the resolved python3 with `-I`, ported from grant.py and
grant_signers.py with the same messages. With only jq resolvable the case refuses, named:
a Cloud worker always has python3, and one engine keeps the table's answers equal.

<!-- fr:journal kind=decision scope=plan id=p2-held-split created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-held-split · decision · granted.held answers (authority, drift); held_problem composes it unchanged (phase 2)

Phase 1 code changed without a behaviour change: `granted.held_problem` became
`held(...) -> (authority, drift)` plus a two-line `held_problem`, so the shared table's
Python engine reads the same split the shell guard makes (drift judged only once the grant
gives authority). All phase 1 test files pass unedited.

<!-- fr:journal kind=decision scope=plan id=p2-switch-off-on-load created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-switch-off-on-load · decision · The library unsets FR_GRANTS_ACCEPTED and sets it to 0 when it loads; only the two Claude Code entry scripts set it to 1 (phase 2)

`unset` drops an exported value, so no environment can turn grants on: the table runs every
case through the library as Hermes loads it with `FR_GRANTS_ACCEPTED=1` in its environment,
and the Hermes entry scripts refuse end to end (tests/unit/test_hooks_granted.py). OpenCode
and omp go through marker.ts, which refuses the mode, held by the table in
decision-cases.test.ts. The refusal names the reason via the new
`fr_isolation_grant_reason`, which both Claude Code guards add to their deny.

<!-- fr:journal kind=decision scope=plan id=p2-preflight-tmp created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-preflight-tmp · decision · Every command of the Cloud preflight leads with `cd /tmp` or is an fr command the guard allows (phase 2)

The skill arms the shell guard before the preflight runs, so `~/.local/bin/fr --version`,
the `export PATH`, the doctor (`cd /tmp && fr cloud doctor --repo <checkout>`) and the
setup script (saved to /tmp/fr-cloud-setup.sh, run with `cd /tmp && bash
fr-cloud-setup.sh`) all lead with `cd /tmp`; `<checkout>` is the session's working
directory, which the worker fills in. A test feeds each command span of the preflight to
the real guard with a live sentinel. needs_action sentences sit on their own lines so the
commands are never inside one.

<!-- fr:journal kind=discovery scope=plan id=p2-run-start-other-origin created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-run-start-other-origin · discovery · fr run start fetches the switch before it judges a grant, so an origin naming another repo fails at the fetch first (phase 2)

In cloud-grant-refuse.sh a checkout whose origin is set to another repo refuses `fr run
start` with "origin is unreachable" (the fixture serves no such repo) before the grant is
read; the scenario runs that case with `--no-fetch`, where the refusal names "for repo".
Both refuse; only the reason differs with the network.

<!-- fr:journal kind=finding scope=plan id=p2-guard-cost created=2026-12-28T17:01:03+00:00 phase=2 state=open review_scope=in -->
### p2-guard-cost · finding [open] (reviewer: in scope) · Every guarded call in a granted checkout repeats the whole offline grant check (phase 2)

The edit guard checks the grant twice per allowed edit (drift, then validity) and the shell
guard once per Bash call during a pipeline: about ten git calls, one python3 and one
ssh-keygen each. Its cost was not measured, here or in a Cloud container; a cache
keyed on the marker, both ref tips and HEAD would cut it, at the price of a second place
that decides.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-28T17:01:03+00:00 phase=2 lens=security step=implement-phase -->
### lens-security-1 · lens · the shell guard gains a write-authority path (signature, signer lists, origin rule) that must match Python exactly (phase 2)

<!-- fr:journal kind=finding scope=plan id=p1-docs-stale-resolved created=2026-12-28T17:01:03+00:00 phase=2 state=fixed resolves=p1-docs-stale -->
### p1-docs-stale-resolved · finding [fixed] · resolves p1-docs-stale: fr docs check reports three pages stale for this branch (phase 2)

docs/explainers/fr-isolation.md is edited (the granted mode, its checks and drift);
docs/explainers/fr-audit.md and docs/reference/workflow-shapes.md still hold and are stamped
in .docs-reviews/feat-batch-cloud-worker-adoption.yaml, with fr-triage, fr-wave-driver,
herdr-control-sessions, omp and the explainer index that phase 2 reached too.
`fr docs check --base origin/main` passes (39 pages current).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-28T17:01:03+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

The granted case is one subshell check in the library plus a python3 helper for the checks git does not answer; the only Python change is granted.held, the (authority, drift) split held_problem now composes, so the table drives the split the shell makes. The shell's copy of the grant and SHAPE rules is deliberate: a hook cannot import fr, and the shared table holds the two together.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-28T17:01:03+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

doctor --repo reuses cloud.repo_root_of, the brief's new lines sit in the existing preflight list, the setup script gained one line: nothing duplicated to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-28T17:01:03+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

cloud-grant-refuse.sh reuses phase 1's _grant_fixture.sh, cloud-grant-live.sh follows herdr-opencode-live.sh's contract, and the rest is prose and mirrors regenerated by the sync scripts.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · fr-approval-guard.sh never enables grants, so an unbound session in a granted checkout may run gh pr merge (phase 2)

Raised by Phase2Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · The brief's export PATH does not persist between Bash calls, so a worker with fr off PATH cannot enter isolation and the guard refuses the obvious recoveries (phase 2)

Raised by Phase2Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · The shell grant check runs git, python3 and ssh-keygen with no time limit and can fetch over the network; a timed-out hook does not block the call (phase 2)

Raised by Phase2Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · cloud-grant-live.sh step 2 installs the newest stable release, not the branch's pre-release, so the walk cannot be completed as written (phase 2)

Raised by Phase2Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · The shell check honours GIT_DIR and other repository-selecting variables that Python strips, so another repo's refs can supply the signer lists (phase 2)

Raised by Phase2Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · The shell accepts a quiet switch with broken YAML, unknown keys or an unsupported schema that Python refuses (phase 2)

Raised by Phase2Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · The renewal docs and deny text omit that an expired worker with unpushed commits needs its original request signed again (phase 2)

Raised by Phase2Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · A marker mode or toplevel with a trailing newline is accepted by the shell and refused by Python (phase 2)

Raised by Phase2Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · A grant check that dies (killed, or out of processes) returns a code other than 1, which _fr_marker_valid now counts as valid, so an expired grant allows edits and shell commands; the old code refused (phase 2)

Raised by Phase2FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r10 · finding [open] (reviewer: in scope) · The quiet-switch step of the grant check drops its exit status and reads empty output as quiet, so a step that dies passes a repo whose switch says repo (phase 2)

Raised by Phase2FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r11 · finding [open] (reviewer: in scope) · A dead mode read or toplevel lookup inside fr_isolation_drift_reason prints nothing, which fr_isolation_decide_edit reads as no drift, so an edit is allowed in a granted checkout that has drifted; the old commit does the same (phase 2)

Raised by Phase2FixCheckB.

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r12 · finding [open] (reviewer: in scope) · The mode-read cases of test_a_dead_read_around_the_check_never_allows_a_drifted_edit never kill anything: the stub counts calls with wc -l over a log of "$*", and one mode read logs 20 lines, so the count never equals 1 or 2; 8 of 16 cases per bash pass without testing p2-r11's mode-read half (phase 2)

Raised by Phase2FixCheckC.

<!-- fr:journal kind=finding scope=plan id=p2-r13 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r13 · finding [open] (reviewer: in scope) · fr_isolation_decide_edit now returns 1 for a granted marker with no authority (answer 1) before the not-fr-enabled and .fr/isolation-allow rules, so an allowlisted path under an expired or copied grant, and any edit in a repo that is not fr-enabled but holds such a marker, is denied where the old commit and the isolation rule's steps 2 and 5 allow it (phase 2)

Raised by Phase2FixCheckC.

<!-- fr:journal kind=finding scope=plan id=p2-r14 created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=in -->
### p2-r14 · finding [open] (reviewer: in scope) · fr_isolation_decide_edit lets every answer 1 fall through to the allowlist, including a grant check that died or timed out, so in a drifted granted checkout one killed step (ssh-keygen verify, or the check subshell) allows an edit to a path in .fr/isolation-allow that the same hook refuses for drift with every step alive and that ee4924f773 refused; no test kills a step with an allowlisted path (phase 2)

Raised by Phase2FixCheckD. Only paths the operator put in `.fr/isolation-allow` are affected; every other path stays refused. Fix: in `fr_isolation_decide_edit`, fall through to the allowlist only on a proven refusal, and refuse when the check died, timed out or could not run a step; add an allowlisted case to the dead-step tests.

<!-- fr:journal kind=finding scope=plan id=p2-approval-awk created=2026-12-28T20:04:11+00:00 phase=2 state=open review_scope=out -->
### p2-approval-awk · finding [open] (reviewer: out of scope) · The approval guard lets a command through when awk crashes (phase 2)

Older than this change: `fr_approval_match` in `hooks/lib/fr-approval-command.sh` reads any awk failure as no match, so `gh pr merge` passes. Phase2FixCheckB measured awk ending with status 139 in 12 of 300 runs under Homebrew bash 5.3 on macOS, and in none under bash 3.2.

<!-- fr:journal kind=decision scope=plan id=p2-switch-narrow created=2026-12-28T20:04:11+00:00 phase=2 -->
### p2-switch-narrow · decision · The shell guard reads only the switch's placement line (phase 2)

A hook has no YAML parser, so a quiet switch with an unknown schema, an unknown key or broken YAML elsewhere is refused by Python and read as quiet by the shell. The switch is not the authority: the signature, both signer lists, the life, the session, the repo and the path still have to hold. The shared table states both answers for the three cases (p2-r6).

<!-- fr:journal kind=discovery scope=plan id=p2-executor-model created=2026-12-28T20:04:11+00:00 phase=2 -->
### p2-executor-model · discovery · The phase 2 implementer ran on claude-opus-5-5, not the 5-6 its claim names (phase 2)

The orchestrator claimed phase/2/implement-phase with the wrong model name. The session transcript of Phase2Executor2289 names claude-opus-5-5.

<!-- fr:journal kind=discovery scope=plan id=p2-stray-files created=2026-12-28T20:04:11+00:00 phase=2 -->
### p2-stray-files · discovery · A debug run of the grant check wrote 19 scratch files into a real bin directory (phase 2)

A variable that the check and `fr_git_resolve` both set sent the check's private files to a directory on PATH on the operator's machine. The implementer deleted them; the listing taken before showed only the check's own files. The names no longer collide, and the check refuses without an absolute, existing private directory. The operator was told.

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-12-28T20:04:11+00:00 phase=2 -->
### p2-review · review · Phase 2 review: 14 findings, 13 fixed and confirmed, 1 left open (phase 2)

Phase2Reviewer2289 raised p2-r1 to p2-r8 and measured p2-guard-cost. Four fix checks by fresh reviewers followed (Phase2FixCheckA to Phase2FixCheckD); the operator allowed the fourth. They confirmed p2-r1 to p2-r13 fixed at e6c5cdf6d5. p2-r14, low, was raised by the last check and is not fixed.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: fr-approval-guard.sh never enables grants, so an unbound session in a granted checkout may run gh pr merge (phase 2)

The approval guard accepts grants; every hook script that judges a marker states its choice, held by a test. Fixed at 794a2a82f5.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: The brief's export PATH does not persist between Bash calls, so a worker with fr off PATH cannot enter isolation and the guard refuses the obvious recoveries (phase 2)

Every fr command of the brief carries its own PATH; the test runs each in a new shell. Fixed at 794a2a82f5.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: The shell grant check runs git, python3 and ssh-keygen with no time limit and can fetch over the network; a timed-out hook does not block the call (phase 2)

Every helper is bounded, running out refuses, and no read can fetch. Fixed at 794a2a82f5.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: cloud-grant-live.sh step 2 installs the newest stable release, not the branch's pre-release, so the walk cannot be completed as written (phase 2)

The walk installs the branch's own rc tag. Fetching it from GitHub in a real Cloud environment is not tried yet. Fixed at 794a2a82f5.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: The shell check honours GIT_DIR and other repository-selecting variables that Python strips, so another repo's refs can supply the signer lists (phase 2)

The check drops the repository-selecting GIT_* variables that Python drops. Fixed at 794a2a82f5.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: The shell accepts a quiet switch with broken YAML, unknown keys or an unsupported schema that Python refuses (phase 2)

The narrow reader stays, with both answers in the shared table: decision p2-switch-narrow. Fixed at 794a2a82f5.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: The renewal docs and deny text omit that an expired worker with unpushed commits needs its original request signed again (phase 2)

The docs, both deny texts and the walk say to sign the first request again. Fixed at 794a2a82f5.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: A marker mode or toplevel with a trailing newline is accepted by the shell and refused by Python (phase 2)

The raw mode and toplevel are judged in the Python helper. Fixed at 794a2a82f5.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: A grant check that dies (killed, or out of processes) returns a code other than 1, which _fr_marker_valid now counts as valid, so an expired grant allows edits and shell commands; the old code refused (phase 2)

A grant holds only when the check prints its own tagged final answer with the matching status. Fixed at 06045d0ea5.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r10 -->
### p2-r10-resolved · finding [fixed] · resolves p2-r10: The quiet-switch step of the grant check drops its exit status and reads empty output as quiet, so a step that dies passes a repo whose switch says repo (phase 2)

The placement step prints `quiet` and exits 0, or the grant refuses. Fixed at 06045d0ea5.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r11 -->
### p2-r11-resolved · finding [fixed] · resolves p2-r11: A dead mode read or toplevel lookup inside fr_isolation_drift_reason prints nothing, which fr_isolation_decide_edit reads as no drift, so an edit is allowed in a granted checkout that has drifted; the old commit does the same (phase 2)

The edit gate reads the answer computed in its own shell and refuses drift, or a mode it could not read. Fixed at ee4924f773.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r12 -->
### p2-r12-resolved · finding [fixed] · resolves p2-r12: The mode-read cases of test_a_dead_read_around_the_check_never_allows_a_drifted_edit never kill anything: the stub counts calls with wc -l over a log of "$*", and one mode read logs 20 lines, so the count never equals 1 or 2; 8 of 16 cases per bash pass without testing p2-r11's mode-read half (phase 2)

One counted line per call; each case proves that its kill fired or that the read is gone. Fixed at e6c5cdf6d5.

<!-- fr:journal kind=finding scope=plan id=p2-r13-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-r13 -->
### p2-r13-resolved · finding [fixed] · resolves p2-r13: fr_isolation_decide_edit now returns 1 for a granted marker with no authority (answer 1) before the not-fr-enabled and .fr/isolation-allow rules, so an allowlisted path under an expired or copied grant, and any edit in a repo that is not fr-enabled but holds such a marker, is denied where the old commit and the isolation rule's steps 2 and 5 allow it (phase 2)

Only drift refuses early; no authority goes on to the not-fr-enabled and allowlist rules as before. Fixed at e6c5cdf6d5.

<!-- fr:journal kind=finding scope=plan id=p2-guard-cost-resolved created=2026-12-28T20:04:11+00:00 phase=2 state=fixed resolves=p2-guard-cost -->
### p2-guard-cost-resolved · finding [fixed] · resolves p2-guard-cost: Every guarded call in a granted checkout repeats the whole offline grant check (phase 2)

Measured on a loaded Mac: an allowed edit took about 0.79 s in an fr worktree and 1.50 s in a granted checkout. The edit guard ran the check twice; it now runs it once (0.84 s before, 0.63 s after, on another run). Phase2FixCheckD counted one signature check per allowed edit at e6c5cdf6d5. Not measured in a Cloud container.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-cloud-worker-adoption-6c12b37d9b38 created=2026-12-28T20:04:14+00:00 phase=2 decided_by=operator -->
### review-rounds-feat-batch-cloud-worker-adoption-6c12b37d9b38 · decision · the operator marks 2 open finding(s) as follow-ups (phase 2)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p2-approval-awk
- p2-r14

<!-- fr:journal kind=finding scope=plan id=p2-approval-awk-resolved created=2026-12-28T20:04:14+00:00 phase=2 state=open resolves=p2-approval-awk out_of_scope=true answered_by=operator -->
### p2-approval-awk-resolved · finding [out-of-scope] · resolves p2-approval-awk: The approval guard lets a command through when awk crashes (phase 2)

A known open defect: the operator's answer to review-rounds-feat-batch-cloud-worker-adoption-6c12b37d9b38.

<!-- fr:journal kind=finding scope=plan id=p2-r14-resolved created=2026-12-28T20:04:14+00:00 phase=2 state=open resolves=p2-r14 out_of_scope=true answered_by=operator -->
### p2-r14-resolved · finding [out-of-scope] · resolves p2-r14: fr_isolation_decide_edit lets every answer 1 fall through to the allowlist, including a grant check that died or timed out, so in a drifted granted checkout one killed step (ssh-keygen verify, or the check subshell) allows an edit to a path in .fr/isolation-allow that the same hook refuses for drift with every step alive and that ee4924f773 refused; no test kills a step with an allowlisted path (phase 2)

A known open defect: the operator's answer to review-rounds-feat-batch-cloud-worker-adoption-6c12b37d9b38.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · The printed `grant sign` command pre-fills --session and --branch from the worker's own request, so R5's check that the operator names what they launched always passes when the command is pasted (grant.py:362-373; medium, reproduced: a worker launched on feat/x got `main` signed and adopted)

Raised by LensSecurity2289.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · docs/cloud-setup.md and the isolation_grant_cmd.py docstring say an agent cannot sign, but a process with no terminal signs through a pseudo-terminal it opens when the key has no passphrase; state the limit and recommend a passphrase or touch key (low, reproduced)

Raised by LensSecurity2289.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test holds the shell guard's own grant-field checks (fr-isolation-decision.sh:736-748, 1194-1196): removing its role, version, unknown-field and canonical-text checks, the ancestry reads' --no-replace-objects and the ssh-keygen "Good" match leaves the shared table and both hook suites passing; add table cases (medium, reproduced)

Raised by LensTests2289.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · The limits on what up --grant may take over are untested (granted.py:146, 342, 346, 360, 427 and adoption's several-branches refusal): removing the other-mode-marker refusal, the external-marker exemption (R16), the --base/--stealth/--acts-for refusals and the restore of the old marker on a failed renewal leaves every test passing (medium, reproduced)

Raised by LensTests2289.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The approval cases of test_hooks_granted_dead_steps.py are flaky under Homebrew bash 5.3 on a loaded Mac (3 of 100 on unmutated code, "the kill never fired"): the awk stub at lines 93-108 retries on status 139, but no awk run failed; the status is lost outside awk (low, reproduced on macOS, not tried on Linux)

Raised by LensTests2289.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · docs/cloud-setup.md:140-144 says a push that skipped review cannot add a signer, but fr cannot see bypass actors, trusts content from before the rule, and any write login can approve (config/protection.py:84-94, docs/merge-protection.md:558)

Raised by LensDocs2289.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · docs/cloud-setup.md:113-117, the fr-isolation skill bullet and the explainer say up prints a grant request without saying quiet and GitHub only; under repo, stealth or another forge no request is printed and no way out is given (granted.py:153, grant_signers.py:229)

Raised by LensDocs2289.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · docs/cloud-setup.md:128-129 says nothing in fr starts a session or runs a standing service, which the same page's cloud driver section contradicts; the claim holds only for grants

Raised by LensDocs2289.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · The index.md stamp is wrong (index.md:70 says every run is in a worktree outside the clone), and fr-isolation.md:59,133-134 and SKILL.md:43,105-107 still state worktree-only, down-refuses-open-PR and three-mode gc claims that are false for granted

Raised by LensDocs2289.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-28T21:26:05+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · docs/cloud-setup.md:145-161 invites more signers but never names --signer, which defaults to operator, so a signer listed under another name produces a grant the worker refuses

Raised by LensDocs2289.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-28T21:26:05+00:00 state=open review_scope=out -->
### l-docs-accuracy-r6 · finding [open] (reviewer: out of scope) · docs/reference/hermes.md:16 says super-fr runs on three harnesses and omits omp, while docs/omp.md says four

Raised by LensDocs2289.

<!-- fr:journal kind=decision scope=plan id=l-sign-terminal-limit created=2026-12-28T21:26:05+00:00 -->
### l-sign-terminal-limit · decision · The terminal check at signing is a guard against habit, not proof that a person signs

The spec's R5 says that `sign` refuses without a terminal, so an agent cannot sign. The check stays, but the conclusion is too strong: a process can open a pseudo-terminal, and a key without a passphrase then signs. The key's passphrase or touch is what holds a person to it, and the operator page says so (l-security-r2). This step cannot edit the spec.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-28T21:26:05+00:00 -->
### lens-review · review · Lens review: security, tests and docs-accuracy; 11 findings, 10 fixed, 1 out of scope

LensSecurity2289, LensTests2289 and LensDocs2289 read the whole change. LensFixCheckA confirmed the ten in-scope fixes at 41a2d6ff9b and raised nothing new. l-docs-accuracy-r6 is older than this change.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: The printed `grant sign` command pre-fills --session and --branch from the worker's own request, so R5's check that the operator names what they launched always passes when the command is pasted (grant.py:362-373; medium, reproduced: a worker launched on feat/x got `main` signed and adopted)

The printed `sign` command leaves the session and the branch to the operator, as quoted placeholders that `sign` refuses. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: docs/cloud-setup.md and the isolation_grant_cmd.py docstring say an agent cannot sign, but a process with no terminal signs through a pseudo-terminal it opens when the key has no passphrase; state the limit and recommend a passphrase or touch key (low, reproduced)

The docs and the docstring say that the terminal check guards against habit and is no boundary, and recommend a key with a passphrase or a touch. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: docs/cloud-setup.md:140-144 says a push that skipped review cannot add a signer, but fr cannot see bypass actors, trusts content from before the rule, and any write login can approve (config/protection.py:84-94, docs/merge-protection.md:558)

The page names the three limits of the signer list and links to merge protection. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: docs/cloud-setup.md:113-117, the fr-isolation skill bullet and the explainer say up prints a grant request without saying quiet and GitHub only; under repo, stealth or another forge no request is printed and no way out is given (granted.py:153, grant_signers.py:229)

Quiet placement on GitHub is named in each place, with the way out for the others. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: docs/cloud-setup.md:128-129 says nothing in fr starts a session or runs a standing service, which the same page's cloud driver section contradicts; the claim holds only for grants

The sentence covers grants only. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: The index.md stamp is wrong (index.md:70 says every run is in a worktree outside the clone), and fr-isolation.md:59,133-134 and SKILL.md:43,105-107 still state worktree-only, down-refuses-open-PR and three-mode gc claims that are false for granted

The index is edited and its stamp gone; the older sentences in the explainer and the skill know the mode. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: docs/cloud-setup.md:145-161 invites more signers but never names --signer, which defaults to operator, so a signer listed under another name produces a grant the worker refuses

The signing step names `--signer`. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test holds the shell guard's own grant-field checks (fr-isolation-decision.sh:736-748, 1194-1196): removing its role, version, unknown-field and canonical-text checks, the ancestry reads' --no-replace-objects and the ssh-keygen "Good" match leaves the shared table and both hook suites passing; add table cases (medium, reproduced)

Six table cases, each turned red by a mutant without its check. Python's `grant.verify` now needs ssh-keygen's Good line too. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: The limits on what up --grant may take over are untested (granted.py:146, 342, 346, 360, 427 and adoption's several-branches refusal): removing the other-mode-marker refusal, the external-marker exemption (R16), the --base/--stealth/--acts-for refusals and the restore of the old marker on a failed renewal leaves every test passing (medium, reproduced)

Tests for each limit, each turned red by its mutant. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-28T21:26:05+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The approval cases of test_hooks_granted_dead_steps.py are flaky under Homebrew bash 5.3 on a loaded Mac (3 of 100 on unmutated code, "the kill never fired"): the awk stub at lines 93-108 retries on status 139, but no awk run failed; the status is lost outside awk (low, reproduced on macOS, not tried on Linux)

The whole hook call is made again until the kill fires, at most 5 times; 100 runs under load on macOS without a failure. Not tried on Linux under load. Fixed at 41a2d6ff9b, confirmed by LensFixCheckA.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-28T21:26:05+00:00 state=open resolves=l-docs-accuracy-r6 out_of_scope=true -->
### l-docs-accuracy-r6-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r6: docs/reference/hermes.md:16 says super-fr runs on three harnesses and omits omp, while docs/omp.md says four

The sentence on the Hermes page is older than this change, which edits another part of that page.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved-2 created=2026-12-28T22:24:26+00:00 state=open resolves=l-docs-accuracy-r6 tracked_by=https://github.com/derio-net/super-fr/issues/2298 -->
### l-docs-accuracy-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2298] · resolves l-docs-accuracy-r6: docs/reference/hermes.md:16 says super-fr runs on three harnesses and omits omp, while docs/omp.md says four

Filed at deliver as https://github.com/derio-net/super-fr/issues/2298.

<!-- fr:journal kind=decision scope=plan id=ops-after-delivery created=2026-12-29T07:28:34+00:00 -->
### ops-after-delivery · decision · The live walk is packaged as fr ops, after delivery

The operator refused a delivery whose pre-merge walk was prose and loose commands: every manual operation must be an fr op. The plan now has 16 pre-merge ops for row cloud-grant-live-walk and one post-merge op that archives the trial repo and deletes the walk's pre-releases, so the run owes ops-pre and ops-post. OpsReview2289 reviewed the set: 13 findings, then a recheck with 6 more. All are addressed; the last changes (the trial branch named after the PR head, the republish command, record-walk after an undo, the tag fallback) were checked by running the read-only checks and a syntax pass, not by another reviewer. LateDiffReview2289 read the product commits after the lens review (41a2d6ff9b..81e497c040): correct, one weak assertion, fixed at dce5f71b31. The gap in fr itself is derio-net/super-fr#2307.

<!-- fr:journal kind=decision scope=plan id=op-trust-1 created=2026-12-29T09:59:29+00:00 decided_by=operator -->
### op-trust-1 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 3be0050e75f56791bbee99e4a9a193376cc7a1747e0ef6502eb44584b4f5983d

<!-- fr:journal kind=op scope=plan id=op-walk-repo-1 created=2026-12-29T10:10:23+00:00 -->
### op-walk-repo-1 · op · op walk-repo: done

op: walk-repo
result: done
reason: applied by fr ops apply; check passed after
phase: pre-merge

<!-- fr:journal kind=op scope=plan id=op-list-signer-1 created=2026-12-29T10:23:28+00:00 -->
### op-list-signer-1 · op · op list-signer: done

op: list-signer
result: done
reason: applied by fr ops apply; check passed after
phase: pre-merge

<!-- fr:journal kind=op scope=plan id=op-protect-signers-1 created=2026-12-29T12:42:21+00:00 -->
### op-protect-signers-1 · op · op protect-signers: done

op: protect-signers
result: done
reason: applied by fr ops apply; check passed after
phase: pre-merge

<!-- fr:journal kind=op scope=plan id=op-prerelease-1 created=2026-12-29T12:57:57+00:00 -->
### op-prerelease-1 · op · op prerelease: done

op: prerelease
result: done
reason: applied by fr ops apply; check passed after
phase: pre-merge

<!-- fr:journal kind=op scope=plan id=op-trial-batch-1 created=2026-12-29T13:01:11+00:00 -->
### op-trial-batch-1 · op · op trial-batch: open

op: trial-batch
result: open
reason: no trial issue
phase: pre-merge

<!-- fr:journal kind=op scope=plan id=op-trial-batch-2 created=2026-12-29T13:22:12+00:00 -->
### op-trial-batch-2 · op · op trial-batch: done

op: trial-batch
result: done
reason: found done by its check; apply not run
phase: pre-merge

<!-- fr:journal kind=op scope=plan id=op-cloud-environment-1 created=2026-12-29T14:09:13+00:00 -->
### op-cloud-environment-1 · op · op cloud-environment: proof

op: cloud-environment
result: proof
reason: Cloud environment created for the trial repo; its setup script installs rc/feat-batch-cloud-worker-adoption/8b2ee14a3192
phase: pre-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-trial-batch-3 created=2026-12-29T14:54:33+00:00 -->
### op-trial-batch-3 · op · op trial-batch: done

op: trial-batch
result: done
reason: applied by fr ops apply; check passed after
phase: pre-merge

<!-- fr:journal kind=op scope=plan id=op-start-worker-1 created=2026-12-29T14:59:57+00:00 -->
### op-start-worker-1 · op · op start-worker: proof

op: start-worker
result: proof
reason: Fresh session on the batch branch, fr 11.12.0 from the pre-release; isolation refused, worker ended BLOCKED with a grant request; one test Edit was refused by the hook; nothing changed
phase: pre-merge
attested_by: operator

<!-- fr:journal kind=discovery scope=plan id=walk-1-main-hooks created=2026-12-29T16:04:11+00:00 -->
### walk-1-main-hooks · discovery · First live walk: the Cloud session ran main's hooks, not the pre-release's

The walk on 8b2ee14a31 stopped at observe-adoption. The grant was signed and adopted (mode granted), then the hooks refused every shell command and the edit. Claude Code had re-fetched the plugin marketplace from GitHub main at about the session's start, and main's hooks do not know grants. The setup script now registers the marketplace as the pre-release checkout (3fe94597b7), reproduced with the claude CLI; a real session start is still to be shown. The ops now prove the hooks before signing. A first session on another branch made an ordinary worktree and needed no grant, as designed. The product side is derio-net/super-fr#2331.

<!-- fr:journal kind=decision scope=plan id=op-trust-2 created=2026-12-29T17:55:52+00:00 decided_by=operator -->
### op-trust-2 · decision · op-trust: the operator trusted this op set (audit only; never read back)

sha256: 548d0d152b410feb9b2332501172c3f428d9dd0b56ac2d9d6bd9f041d602db4b

<!-- fr:journal kind=op scope=plan id=op-prerelease-2 created=2026-12-29T17:57:50+00:00 -->
### op-prerelease-2 · op · op prerelease: done

op: prerelease
result: done
reason: applied by fr ops apply; check passed after
phase: pre-merge

<!-- fr:journal kind=op scope=plan id=op-trial-batch-4 created=2026-12-29T17:59:17+00:00 -->
### op-trial-batch-4 · op · op trial-batch: done

op: trial-batch
result: done
reason: applied by fr ops apply; check passed after
phase: pre-merge

<!-- fr:journal kind=op scope=plan id=op-cloud-environment-2 created=2026-12-29T18:06:23+00:00 -->
### op-cloud-environment-2 · op · op cloud-environment: proof

op: cloud-environment
result: proof
reason: New Cloud environment for the trial repo; its setup script installs rc/feat-batch-cloud-worker-adoption/c6c094bcede4
phase: pre-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-sign-grant-1 created=2026-12-29T18:19:09+00:00 -->
### op-sign-grant-1 · op · op sign-grant: proof

op: sign-grant
result: proof
reason: Signing for branch main was refused because the request names another branch; signing for feat/batch-grant-walk-c6c094b showed every field, asked at the terminal and printed a grant for 72 hours
phase: pre-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-observe-adoption-1 created=2026-12-29T19:17:00+00:00 -->
### op-observe-adoption-1 · op · op observe-adoption: proof

op: observe-adoption
result: proof
reason: mode granted; one checkout of the batch branch; HEAD unchanged; shell ran; the Edit refused before is now allowed, then undone; origin github.com; session id prefix 01Rr, length 32
phase: pre-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-start-worker-2 created=2026-12-29T19:21:29+00:00 -->
### op-start-worker-2 · op · op start-worker: proof

op: start-worker
result: proof
reason: New session on the batch branch, fr 11.13.0 from the pre-release; ended BLOCKED with a grant request; all 3 hook copies have the grant check; test Edit refused; nothing changed
phase: pre-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-observe-reach-1 created=2026-12-29T19:23:24+00:00 -->
### op-observe-reach-1 · op · op observe-reach: proof

op: observe-reach
result: proof
reason: Worker pushed only its batch branch and fr; none of its commits on main or fr-config; draft PR changes only NOTES.md; no second product checkout, no other remote
phase: pre-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-new-session-refused-1 created=2026-12-31T11:14:17+00:00 -->
### op-new-session-refused-1 · op · op new-session-refused: proof

op: new-session-refused
result: proof
reason: Second session on the same branch, fr 11.13.0: isolation up refused the still-valid 72-hour grant because it names another session; the new session edited nothing
phase: pre-merge
attested_by: operator

<!-- fr:journal kind=op scope=plan id=op-renew-after-expiry-1 created=2026-12-31T11:18:33+00:00 -->
### op-renew-after-expiry-1 · op · op renew-after-expiry: proof

op: renew-after-expiry
result: proof
reason: After the hour the Edit and shell were refused as expired. A 72-hour grant for the first request word renewed it: the Edit worked, unpushed commit 1f8ed13 was still there
phase: pre-merge
attested_by: operator
