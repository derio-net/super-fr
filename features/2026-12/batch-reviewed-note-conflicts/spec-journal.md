<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-reviewed-note-conflicts

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-24T16:21:52+00:00 input=true -->
### operator-brief · discovery · The operator's brief, batch reviewed-note-conflicts

batch reviewed-note-conflicts

Batch `reviewed-note-conflicts` of derio-net/super-fr: 1 issues, delivered as ONE pull request.

Batch title: Two PRs that restamp one page no longer conflict

super-fr#2182
Docs pages: every PR that restamps a page edits the same reviewed line, so parallel PRs conflict
Every restamp edits one shared `reviewed:` line, so any two PRs touching a page's covered code conflict. Seen on #2162, #2167 and 17 pages of #2141; each resolution voids approvals.
Note: Land it while no other PR is open: it rewrites most pages. Keep `fr docs check` as strict.

Why these belong together: Only #2182. First of wave 37 and alone: it changes how docs pages carry their review stamp, so it touches most pages. Two PRs that only restamp a page must merge without a conflict in git and on the forge, and the check must stay as strict. Propose the format to the operator in the question round. Focused tests, the bounded tier and CI. New sessions on Opus only. Leave the PR draft; never approve or merge.

The issue's "Wanted":
- Two PRs that only restamp the same page merge without a conflict, in git and on the forge.
- The check stays as strict: a covered change still needs a page edit or a new stamp from that PR.
- Old pages stay readable, with a migration or a tolerant reader. History that git already holds need not stay in the page.
The design is open. A stamp kept outside the page, one file per change like `.changes/`, is one option.

<!-- fr:journal kind=decision scope=spec id=q1-stamp-format created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q1-stamp-format · decision · A stamp is one file per pull request, .docs-reviews/<branch-slug>.yaml

Question 1. Chosen over one file per page and pull request (17 files for 17 pages) and a commit trailer (not in the diff, lost by a squash).

<!-- fr:journal kind=decision scope=spec id=q2-old-line created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q2-old-line · decision · The reviewed line leaves this repo's pages and stays readable elsewhere

Question 2. A test here keeps it from coming back. Accepted cost - an installed fr 11.4 reports these pages as bad until the release is installed; `uv run fr` works.

<!-- fr:journal kind=decision scope=spec id=q3-cleanup created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q3-cleanup · decision · No automatic cleanup, and the check refuses a pull request that deletes and adds stamps

Question 3. A scratch-repo test showed why: two branches that each delete the same old stamp and add a similar one conflict as rename/rename. Two that only add, or one that only deletes, merge cleanly.

<!-- fr:journal kind=decision scope=spec id=q4-verification created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q4-verification · decision · Verified by candidate, with no post-merge gate

Question 4. A scenario over real git branches with the installed build.

<!-- fr:journal kind=decision scope=spec id=q5-shape created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q5-shape · decision · The run takes fr-goal-light

Question 5. One agentic phase; spec and plan get one combined review.

<!-- fr:journal kind=discovery scope=spec id=mixed-rule-and-the-queue created=2026-12-24T16:21:52+00:00 -->
### mixed-rule-and-the-queue · discovery · The refuse-mix rule must judge one pull request, not a queue combination

ci.yml's docs-check runs `fr docs check` with no --base on pushes to fr-queue branches, and that diffs the combination of several pull requests against main. One of them may delete stamps while another adds some, so R5 reports the finding only with --base and at deliver.
