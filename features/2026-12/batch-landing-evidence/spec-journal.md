<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-landing-evidence

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-26T09:15:17+00:00 input=true -->
### operator-brief · discovery · The brief of batch landing-evidence

batch landing-evidence

Batch `landing-evidence` of derio-net/super-fr: 2 issues, delivered as ONE pull request.

Batch title: A gate is judged by the evidence of the commit that landed

super-fr#1954: the ledger reads the fr branch tip under quiet, not a commit anchored to the merged PR.
`triage/runview.py:39-42` uses the placement tip off repo. Distinguish frozen merge inputs from
legitimately later evidence and authenticate both; pinning all reads to the merge would hide real walks.

super-fr#1885: the driver's gate_blockers check reads the default-branch snapshot, not head-free, so
PR-carried outcomes still discharge an automated gate-pass. Explicitly omitted from merged PR #1935.
`triage/ledger.py:618` still calls gate_blockers without excluding evidence already present at the head.
Under quiet this needs the artifact pin, not a product checkout.

Why these belong together: PRs 3 and 4 of the plan, in one PR. #1954: read the delivered files at the fr
commit that was the tip when the PR landed, found from the forge push log and stored by the driver at the
landing; read later results from after-merge/ at the current tip; hold with a reason when the commit
cannot be told. #1885: exclude the evidence already present at that commit on both automatic routes;
fr gate pass --run stays as it is. Export the push-log reader so that #1971 can use it. The design is
decided: read the operator decisions of 2026-12-22 in the last comments of each issue and do not reopen
them. Line numbers are from v11.1.0, so confirm each defect on main first; one that is gone gets
evidence, not code. Fix small findings in this PR instead of filing them. Ask the operator only for a
real product decision, in one round, after the finding is on record. pytest -n 4 at most, one run at a
time; CI is the suite evidence. New sessions on Opus only. Change no login, token, role or ruleset.
Leave the PR draft; never approve or merge.

<!-- fr:journal kind=discovery scope=spec id=defects-confirmed-on-main created=2026-12-26T09:15:17+00:00 -->
### defects-confirmed-on-main · discovery · Both defects are on main at bcf91c3ff

#1954: `fr.triage.runview.commit_for` returns None for quiet and stealth, and `ledger._snapshot` and
`read_cursors` pass it on, so every file is read at the placement tip.
#1885: `ledger._blockers` calls `gate_blockers(root, state, instance, exit_=exit_)` with no exclusion,
and `gated_rows_at` reads each row with `row_walked(r)`.

<!-- fr:journal kind=discovery scope=spec id=push-log-probed created=2026-12-26T09:15:17+00:00 -->
### push-log-probed · discovery · The forge's push log answers for the fr branch

Read on 2026-12-26 with `per_page=100`: the newest 100 entries of `refs/heads/fr` go back less than a
day, are all of kind `push`, and join up (each `before` is the next older `after`). Pages follow by the
Link header's cursor. A PR's merge time is up to one second after the push of `main` that landed it.
The page cap of 30 is therefore about 3,000 pushes.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-26T09:15:17+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The change decides which evidence passes a merge gate, and who can alter it

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-26T09:15:17+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Every read that fails must hold the gate with a reason, never read as nothing owed

<!-- fr:journal kind=decision scope=spec id=gate-no-questions-brainstorm created=2026-12-26T09:15:48+00:00 -->
### gate-no-questions-brainstorm · decision · Operator gate `brainstorm` cleared without asking

The operator already answered every product question, in the comments of 2026-12-17 and 2026-12-22 on super-fr#1954 and super-fr#1885, and the brief says not to reopen them and to ask only for a new product decision. Exploring the code raised none. Verification is settled there too: sandbox repositories and CI, no step after the merge.
