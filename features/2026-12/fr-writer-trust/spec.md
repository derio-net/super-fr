---
fr_schema: 4
---
# Quiet writer trust: keep history without blocking writers

Decision for derio-net/super-fr#2006 and the review boundary of #1971. The repository is quiet. `fr` is a shared, directly pushed branch; `fr-config` is a different branch with a review rule. No live change is part of this delivery.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | An operator can request the proposed GitHub branch ruleset as JSON offline. It targets only `refs/heads/fr`, active, with no exclusions or bypass actors, and only deletion and non-fast-forward restrictions. The tool has no apply mode. |
| R2 | For an explicit GitHub owner/repo, a read-only audit distinguishes a verified floor (0), known policy gap or writer incompatibility (1), and unavailable or indeterminate evidence (2). It names the reason, never infers safety from a protected flag, and never prints credentials or raw API errors. |
| R3 | Verify the existing `fr` branch, all pages of effective rules and the contributing repository ruleset detail. Require both restrictions from the same exact active repository branch rule with visible empty bypass list. Never silently accept a hidden bypass list, partial or contradictory data, or substitute `fr-config` or classic protection. Report extra constraints separately so protecting history is not mistaken for allowing normal direct writes. |
| R4 | Document the audit, scope, operator-only staged adoption and rollback. Preserve quiet metadata-only and atomic product-plus-metadata writes, bounded replay when another clone wins and refusal on conflict. No writer restriction, PR requirement, required check or signing requirement in the proposal. Explain why branch rules cannot stop hand-added gate labels or permit branch-deletion recovery. Keep #2006 open for operator adoption and a successful audit. |
| R5 | Specify, but do not implement, the independently protected reviewed-fragment pin, its threat model, validation, compatibility, staged enforcement and recovery. Keep #1971 open for consumer enforcement after #2080. Distinguish ledger anchoring (#1954) and merge authorization (#1798). |

## Design

One stdlib script, `python3 scripts/check-fr-history.py OWNER/REPO` or `--proposal` instead of a repo. No ambient repository selection. Validate the argument before invoking `gh api` with GET only on github.com. Read `repos/{repo}/branches/fr` (name, classic `protection.enabled`), `repos/{repo}/rules/branches/fr` (paginate), and `repos/{repo}/rulesets/{id}` for candidate rules from this repository. Require matching identity, source, target, enforcement, exact inclusion, empty exclusions, the corresponding types and an explicit empty `bypass_actors`. An actor hidden by permissions is unknown, not empty. A known nonempty bypass fails that candidate. An inherited or broader rule alone is not the proposed dedicated floor; never advise replacing stronger protection. A different effective rule type or classic protection needs operator review for direct-write compatibility, not a green result. Multiple identical protections need only one proven pair. Missing branch/API access, malformed responses, inconsistent effective/detail facts or incomplete reads must never return success. A passing result means only that the observed rules meet this policy, not that any principal has push access or that past content is authentic. No policy writes or forge credential changes.

The operator page covers a reviewed baseline and backup, disposable canary before adoption, a two-clone race, checks for ordinary and atomic writes and rejected branch deletion/history loss, and rollback confined to the new rule without rewriting `fr`. Any future update restriction must be a separate ruleset so its bypass actors cannot bypass the floor. Inventory host, cloud, gate, close-out and maintenance writers first. A shared account is not a session identity. Administrators who can change rules remain trusted. Existing client vetting (`packages/fr/src/fr/git_policy/vouch.py`) is not server enforcement. `packages/fr/src/fr/git_policy/push.py` sends the vetted tip directly, sometimes with the product ref, retrying at most three times. No change to that path.

Exit 2 also covers invalid arguments and a missing branch (404 cannot distinguish absence from denied access). A verified history floor plus another effective rule type or classic protection returns 1 and reports both facts. Indeterminate evidence takes priority over a finding where needed for the verdict.

Hand-applied `gate:…-passed` labels are forge state outside any branch ruleset. #1798 concerns a related but distinct approval identity problem, not enforcement of gate labels. Keep that residual risk visible on #2006. The old-layout recovery advice in `packages/fr/src/fr/placement/move_write.py` (`_put_aside`) includes deleting a disused branch: finish any necessary move before adoption, never delete an active `fr` or bypass its protection for a routine push.

### Future review contract, not a runtime guarantee

Explain the current fork and reused-head tests, merge-time selection by committer date (`scripts/changes.py`), PR release-note display and release snapshot. A fast-forward commit can change or remove a file, and its date is not authentication. A new review authority outside ordinary writer and session credentials must atomically record the reviewed repository and PR identity, source repo/fork and branch, exact reviewed product head, and digest of the exact reviewed fragment bytes or explicit absence. Include a version and unambiguous digest algorithm. Show the reviewer those bytes and bump/summary before recording; do not capture from mutable state later. Changes invalidate the decision; resolve replacement/revocation from protected state, not the writer. Explicit absence is allowed only when no fragment is required. Missing, stale, conflicting, unavailable or replayed evidence for an enforced PR blocks release, never downgrades to a timestamp. Preserve evidence across branch deletion, reuse, re-runs and release candidates through final release. No mutable PR text, label, writer-controlled hash or session signature is an authority.

Describe the #2080 boundary: check every contributing PR at slot build, pre-landing recomputation and tag verification, including release-only trains. Bind the release to the verified set, not the current global `fr` tip; unrelated appends must not invalidate it. The ancestry and version checks of `spec:2026-12-09-gates-and-queue#R51` and output comparison of `spec:2026-12-09-gates-and-queue#R53a` do not prove review. Define report-only comparison, explicit cutover for outstanding PRs and rollback that stops enforcement rollout without accepting a failing protected input. No implementation or edit of release, gate, queue, approval or ledger paths. No live operation, tracking mutation or new credential.

## Design shape

```diff
+ scripts/check-fr-history.py       # GET-only audit or offline ruleset JSON
+ tests/unit/test_fr_history.py     # API evidence, refusal and local Git cases
+ docs/fr-writer-trust.md           # adoption and future review contract
```

## Verification

gate: security
- fr-history-audit: none — offline GitHub fixtures exercise the command and JSON proposal, including bypass opacity, unrelated rules and failed reads.
- fr-history-concurrency: none — disposable Git remotes and the existing quiet push tests cover direct, atomic, competing and rejected updates. No live rule is applied.
- fr-fragment-review-contract: none — security and docs accuracy reviews of the operator page against the current reader and the draft S4 boundary; no claim of enforcement.

## Test Plan

No post-merge steps. Production policy adoption and S4 integration are outside this change.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-fr-writer-trust--writer-trust | `derio-net/super-fr` | `2026-12-fr-writer-trust--writer-trust` | — |
