# `github-rest` fixtures — captured, never constructed

Captured live on **2026-10-08** from a **Claude Code cloud session** (its egress
proxy refuses GitHub GraphQL with HTTP 403 and allows REST), with `gh api`
2.89.0 against `derio-net/super-fr`, for the REST-only GitHub backend (spec
`2026-10-07-cloud-triage` §A, plan phase 1, P1.T3.S1).

**Every REST success is a byte-for-byte response.** `index.json` maps
the exact request to its file: the key is the `gh api` route, prefixed with the
`-H` header when one was sent through `gh`. Except for the four anonymous GETs
described below, the command was
`gh api [-H <header>] <route>`. A request that failed is stored as
`*.error.json`: `{exit, stdout, stderr}` exactly as gh gave them, and flagged
`"error": true` in the index. Nothing was subset, re-serialised or edited.

What each group is for:

- the repo, viewer, labels, two `per_page=2` pages of open issues (the
  pagination case), issue 1074 and its comments, the open PRs, open draft PR
  1080 with its files, reviews, check runs, combined status and Actions runs,
  `branches/main`, `rules/branches/main`, an unprotected branch
  (`feat%2Fcloud-triage`), a missing issue (404), `.fr/triage.yaml` at `HEAD`
  (raw), PR 852 found by head branch with its files: the client's reads
  (`tests/unit/test_real_ghrestclient.py`, `test_github_rest_no_graphql.py`);
- `issues/<n>` for every issue in `../triage/super-fr-issues.json` and
  `../triage/dedupe-calibration.json`, `pulls/<n>` for every closed or merged PR
  in `../triage/super-fr-prs.json`, PR 1044 (`../gh/pr-view-adopt.json`), and the
  check runs, status and Actions runs of PR 1038's head `f1919d4`
  (`../triage/super-fr-rerun-checks.json`): the contract test
  (`tests/unit/test_github_rest_contract.py`);
- issue 430's timeline plus the check runs, status and Actions runs of the heads
  of the PRs it names (517, 508): `list_linked_prs`.

Two requests the cloud token is refused, kept because the refusal is the fact:

- `branches/main/protection/required_status_checks` → 403 "Resource not
  accessible by integration" (it needs admin). The client reads the required
  contexts from `branches/{base}`'s `protection` summary and the ruleset rules
  instead.
- `orgs/derio-net/repos` → 403: "sessions are bound to their configured
  repositories". An org scope's repo list cannot be read from the cloud.

`refused/` holds the stderr of the two GraphQL-backed commands the proxy refuses,
captured in the same session (both exited 1, stdout empty):
`gh api graphql -f query='{viewer{login}}'` (`graphql.stderr`) and
`gh pr list --repo derio-net/super-fr --limit 1 --json number`
(`pr-list.stderr`).

Also in `refused/`, from the same session: `label-create-exists.{stdout,stderr}`,
the 422 of `gh api repos/derio-net/super-fr/labels -f name=bug -f color=d73a4a -f
description=x` (exit 1; the label exists, so nothing was written) — what
`ensure_labels` reads as "update it instead". `contents/docs/no-such-path` is the
captured 404 of a missing path.

Captured 2026-10-08 in a later session of the same run (review finding p1-r1):
`label-remove-absent.{stdout,stderr}`, the 404 "Label does not exist" of `gh api
-X DELETE repos/derio-net/super-fr/issues/1074/labels/fr-capture-no-such-label`
(a label the repo does not have, so nothing could be removed), which
`edit_issue_labels` reads as "already absent"; and
`label-remove-missing-issue.{stdout,stderr}`, the plain 404 "Not Found" of the
same DELETE on issue 99999999, which it still raises. Both exited 1.

Captured 2026-10-11 from a host session with `gh api` against
`derio-net/super-fr` (spec `2026-10-11-merge-train-safety` §A, `label_exists`):
`repo_labels_bug.json`, the 200 of `gh api repos/derio-net/super-fr/labels/bug`,
and `repo_labels_approved-fr.error.json`, the 404 "Not Found" of the same route
for `approved-fr` before the label existed (exit 1), which `label_exists` reads
as "missing".

Captured 2026-11-29 from a host session with `gh api` 2.x against
`derio-net/super-fr` (spec `2026-11-29-release-app-hardening-2` §A, who added a trust
label), byte for byte: `repo_issues_1797_events-per_page-100-page-1.json`, the events
of merged PR 1797 (its `approved-fr` added, removed and added again);
`repo_collaborators_YiannisDermitzakis_permission.json` (`admin`) and
`repo_collaborators_octocat_permission.json` (`read`: a public repo answers `read` for
an account that is no collaborator), the route `repo_permission` reads; and
`repo_collaborators_no-such-user-fr-test-xyz_permission.error.json`, the 404 "is not a
user" (exit 1) that `repo_permission` reads as `none`. Both GitHub clients' tests answer
from them (`tests/unit/test_real_ghrestclient.py`).

Captured 2026-12-17 from a host session with `gh api` against `derio-net/super-fr`,
byte for byte (spec `2026-12-07-gates-and-queue` R33, the pushes of a PR's head
branch): `repo_activity_fix_omp-recover-no-brief-per_page-100-page-1.json`, the
repository activity log of PR 2078's head branch, already deleted when it was read
(its newest entry is the deletion); `repo_pulls_2078.json`, the PR (head and base
repository, creation time); and `repo_issues_2078_timeline-per_page-100-page-1.json`,
its timeline, kept because its `committed` event for `f149965` is dated 23:41:42, before
the `ci:run` label of 23:42:56, while the activity log shows that commit pushed at
23:43:03: a commit's own date is not a push time. `head_changes` follows the log. The log
pages by cursor and ignores `page=` (the answer of `page=2` is page 1 again): the
`*-per_page-2-page-<n>.i.txt` files are `gh api -i` stdout, byte for byte, of the same
route at `per_page=2`, the second and third read with the `after` cursor of the previous
answer's `Link: <...>; rel="next"` header (the third holds the branch's creation).

Captured 2026-12-26 from a host session with `gh api -i` against `derio-net/super-fr`,
byte for byte (spec `2026-12-batch-landing-evidence` R3, the push log of a placement
branch): the activity log of this repository's `fr` branch at `per_page=3`. The
`repo_activity_fr-per_page-3-page-<n>.i.txt` files are the first page and the second,
read with the `after` cursor of the first answer's `Link`; `-last-but-one` and `-last`
are the two oldest pages, read with the `after` cursors a walk of the same log at
`per_page=100` and then `per_page=3` handed out. The log reaches back to the branch's
creation: followed with `per_page=100`, it held 1422 entries on 15 pages, 1421 `push`
and, as the very last entry, one `branch_creation` (2026-12-11T14:34:30Z, `before`
forty zeros), with every entry's `before` the `after` of the one below it and no two
entries at the same second. The last page has no `rel="next"` link, only `rel="prev"`.

**Native sub-issues (#2082).** Captured 2026-12-17 on a host, read-only against
public `derio-net/super-fr`. The three pages of issue 1189's children at
`per_page=2` and issue 1191's parent are unmodified anonymous HTTPS response
bodies, not `gh` stdout. Python `urllib.request` sent GETs to
`https://api.github.com/<route>` with `Accept: application/vnd.github+json`
and `User-Agent: super-fr-public-fixture`, without credentials, so the embedded
repository has no viewer permissions. `gh` 2.101.0 captured issue 1191 itself,
the specific "No parent issue found" 404 for 1189, and the GraphQL pages.
`graphql/sub_issues_<number>_page_<n>.json`
is the raw stdout of `gh api graphql -F number=<number> -f query='<query>'`
for the same two issues, adding `-f after=<previous endCursor>` after page 1:

```graphql
query($number:Int!,$after:String){repository(owner:"derio-net",name:"super-fr"){issue(number:$number){id number state repository{nameWithOwner} parent{number repository{nameWithOwner}} subIssues(first:2,after:$after){totalCount nodes{number state repository{nameWithOwner}} pageInfo{hasNextPage endCursor}}}}}
```

No attach operation was run.

**The original GraphQL comparison.** The plan asked for the matching GraphQL-backed `gh --json`
outputs "for the same moment" from a host session. No host session was available
for the original cloud capture.
The contract test compares against the GraphQL captures already in the repo
(`../triage/*.json`, `../gh/pr-view-adopt.json`) where they cover the same
records, and says per record why the two moments agree (a closed PR, a finished
commit's check runs filtered to those that existed at the earlier capture, an
issue whose `updated_at` did not move). Nothing here was written by hand to look
like a GraphQL answer.

**Privacy.** Everything is `derio-net`'s own public repo and its members'
public logins; nothing is third-party under
`.claude/rules/third-party-privacy.md`, and nothing was redacted.

## `commit_checks/` — the CI-evidence reads (plan phase 2, P2.T1.S1)

Captured live on **2026-10-08** from a Claude Code cloud session with `gh api`
against `derio-net/super-fr`, one directory per moment. Each holds the stdout,
byte for byte, of the three routes `GhClient.commit_checks` reads, plus `sha`
(the commit) and `captured-at` (UTC):

- `check-runs.json` — `gh api 'repos/derio-net/super-fr/commits/<sha>/check-runs?filter=latest&per_page=100&page=1'`
- `status.json` — `gh api repos/derio-net/super-fr/commits/<sha>/status`
- `actions-runs.json` — `gh api 'repos/derio-net/super-fr/actions/runs?head_sha=<sha>&per_page=100&page=1'`

The moments:

- `green/` — `d9a76e7b`, phase 1's tested head on PR 1088: every check
  completed `success`, `ci-ok` among them; each check run carries the PR with
  its base sha.
- `pending/` — `43956047`, PR 1088's head while its CI was running: seven test
  shards `in_progress` and **no `ci-ok` check run at all** (a job that `needs`
  others gets its check run only when it starts).
- `rerun/` — `f1919d4`, PR 1038's head: CI ran twice (two check suites of the
  `CI` workflow). The first `ci-ok`, two test shards failed and `coverage`
  skipped; the second run is green throughout. `filter=latest` keeps both
  suites' runs; the PR is merged, so `pull_requests` is empty.

- `green-head/` — `b6604451`, PR 1088's head when read, CI green throughout:
  every check run lists the PR with `head.sha` equal to the commit, so the base
  sha is known (`18fa21e1`). Captured 2026-10-08 for review finding p2-r3,
  which found that `green/` is NOT that case: it was read after the PR's head
  had moved on to `pending/`'s commit, so its runs list the PR with that other
  head, and its base is no longer the CI sha's (`base_sha` "", witness
  `unknown`).

- `deferred-head/` — `8a5d0c74`, PR 1807's head, captured 2026-11-30 from commit
  8a5d0c746's check-runs (and its status and Actions runs, the same three routes) for
  the run-state-ci-cost journal finding `p3-absent-ci-ok-not-requested`. Its `CI` run
  46358251278 took the `deferred` lane: `classify` success, `defer` **cancelled**,
  every other `ci.yml` job skipped, the run itself concluded `cancelled`, and **no
  `ci-ok` check run at all** (the force-cancel ends the run before `ci-ok` starts). So
  on a deferred head the gate is absent, not cancelled. Its `acceptance-report` run
  failed, which is that branch's own state and plays no part in the deferral.

Also captured for phase 2's review (p2-r7), in the root index:
`pulls?head=derio-net:feat/cloud-triage&state=open&per_page=100&page=1`, the
open-PR lookup `GhClient.open_pr_for_head` makes (PR 1088, no file list).

No captured commit in this repo carries a commit status (every `status.json`
has `"statuses": []`): the status-context tests derive their entries from the
captured envelope and say so.

Captured for phase 6 (version drift, R17/R18), in the root index:
`releases/latest` (`repo_releases_latest.json`), the route
`GhClient.latest_release` reads: release `v5.17.1`, captured 2026-10-08 with
`gh api` through a sandboxed session's egress proxy, byte for byte.

## `queue_enforcement/` — is the merge queue enforced (spec 2026-12-batch-queue-delivery-evidence R1, R3)

Captured live on **2026-12-30** (`captured-at`) with `gh api` 2.101.0 against
`derio-net/super-fr`, from an operator's session whose token may read the rulesets'
bypass lists. Each file is gh's stdout, byte for byte:

- `rules-main.json` — `gh api repos/derio-net/super-fr/rules/branches/main`: the
  force-push block of ruleset 17365086 and the strict `ci-ok` rule of ruleset 27838472.
- `ruleset-17365086.json`, `ruleset-27838472.json` — `gh api
  repos/derio-net/super-fr/rulesets/<id>`: both `enforcement: active`, `bypass_actors: []`.
- `annotations-162815645434.json` — `gh api
  'repos/derio-net/super-fr/check-runs/162815645434/annotations?per_page=100&page=1'`: a
  `ci-ok` check run's one annotation, its `ci-lane` notice.

A token that may not see a bypass list gets the ruleset without `bypass_actors`; the
tests derive that case, and every other weakened fact, from a copy of these replies and
say so.
