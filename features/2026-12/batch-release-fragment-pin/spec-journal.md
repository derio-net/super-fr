<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-release-fragment-pin

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-27T07:57:50+00:00 input=true -->
### operator-brief · discovery · The brief of batch release-fragment-pin

batch release-fragment-pin

Batch `release-fragment-pin` of derio-net/super-fr: 1 issue, delivered as ONE pull request.

Batch title: A release uses the fragment that was reviewed

super-fr#1971: fr is unprotected: a person with write access can change another PR's fragment on
fr after review, or forge a commit dated before the merge; closing it fully needs fr protected or
a signed record (a spec-level decision). Mitigations in place: the fork check, R54 shows bump and
summary in the PR body, and the release reads the fragment as of the PR's merge time.
Fragment branch and fork checks in `scripts/changes.py` do not attest the reviewed content. A
writer on unprotected fr can change the input to a release. Bind the release to what was reviewed;
distinct from deletion protection in #2006.
Note: Merged #2086 specifies a protected review pin. Keep open for train and tag enforcement.

Why these belong together: PR 5 of the plan. The release and its check choose the fragment by the
forge push log, with the reader of #1954, never by committer dates; an approval also stores the
fragment's digest and a later change voids it like a diff change. Check first that the workflow
token can read the push log; if it cannot, the driver records the commit and the check verifies
what it can. The design is decided: read the operator decisions of 2026-12-22 in the last comments
of each issue and do not reopen them. Its line numbers are from v11.1.0, so confirm each defect on
main first; one that is gone gets evidence, not code. Fix small findings in this PR instead of
filing them. Ask the operator only for a real product decision, in one round, after the finding is
on record. pytest -n 4 at most, one run at a time; CI is the suite evidence. New sessions on Opus
only. Change no login, token, role or ruleset. Leave the PR draft; never approve or merge.

Issue comment, 2026-12-22 (operator decision): the release reads a fragment as `fr` stood at the
merge, using the push times that the forge records, not committer dates. An approval also stores
the digest of the fragment, and a later change voids it like a diff change. The protected review
record specified in #2086 is not planned. `fr` can no longer be rewritten (its ruleset), which
this relies on.

<!-- fr:journal kind=discovery scope=spec id=defects-confirmed-on-main created=2026-12-27T07:57:50+00:00 -->
### defects-confirmed-on-main · discovery · Both defects are on main at 401ccd7c5

`changes._commit_before` runs `git rev-list -1 --first-parent --before=<mergedAt>`, which compares
committer dates. `changes.load_released` uses it, and both `release_program.pending_fragments` and
`release_check.expected_version` call that. `last_change`/`is_fresh` read `%cI` too.
`ApprovalEvent` holds `head` and `patch_id` only; nothing in `fr.triage.approval` reads a fragment.

<!-- fr:journal kind=discovery scope=spec id=workflow-token-reads-the-push-log created=2026-12-27T07:57:50+00:00 -->
### workflow-token-reads-the-push-log · discovery · The release check's token can read the push log

Read on 2026-12-27: `GET /repos/derio-net/super-fr/activity?ref=refs/heads/fr` answers 200 with no
credential at all, because the repository is public, so the workflow's token can read it. The
`check` job also holds `contents: write`; GitHub asks `contents: read` for this route. So the
check places the fragments itself, and the driver need not record commits for it. The read with the
workflow's own token was not tried.

<!-- fr:journal kind=decision scope=spec id=a-driver-one-release-behind created=2026-12-27T07:57:50+00:00 -->
### a-driver-one-release-behind · decision · The program accepts facts that name no commit

The release program runs from main's tip with facts from the installed driver, which is one
release behind when this lands. Refusing facts without `frCommit` could stop the release that
brings the new driver. The program reads at `fr_sha` then; the check places every PR itself.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-27T07:57:50+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The change decides what a release may contain and when an approval stops counting

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-27T07:57:50+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · A read that fails must hold with a reason, never void, approve or drop a fragment

<!-- fr:journal kind=decision scope=spec id=gate-no-questions-brainstorm created=2026-12-27T07:58:28+00:00 -->
### gate-no-questions-brainstorm · decision · Operator gate `brainstorm` cleared without asking

The operator answered the product questions on super-fr#1971 on 2026-12-22 (push times, not committer dates; the approval stores the digest; the protected record is not planned), and the brief says not to reopen them and to ask only for a real product decision. Exploring the code raised none. Verification follows the sibling delivery of super-fr#1954: sandbox repositories and CI, no step after the merge.

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-release-fragment-pin--fragment-pin-p1 created=2026-12-27T08:00:57+00:00 -->
### tier-2026-12-batch-release-fragment-pin--fragment-pin-p1 · decision · tier: the phase changes the approval gate and the check before a release tag, which every landing relies on
