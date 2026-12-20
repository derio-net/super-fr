---
fr_schema: 4
---
# Owner authorization for one quiet configuration commit

Private repositories whose writers can already push straight to the default branch can move to quiet without losing executable configuration. `fr-config` can move independently, so the owner accepts one commit, never its future writers. Enforcement stays the default. This is upstream super-fr only (#2142).

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Offer explicit grant, inspect and revoke for quiet on github.com only. Revalidate the authenticated personal owner or active organization owner at grant and use. Repository admin, collaborator, bot, pending membership and unknown identity do not suffice. |
| R2 | Store durable per-user authorization privately under ~/.config/fr outside checkouts. Bind canonical host, full name, numeric repository, owner and user IDs, owner type, actual default branch and full fr-config commit. No profile, configuration, local ref, PR, artifact or environment switch grants trust. Reject malformed, mismatched and unsafe records. Permit offline removal. |
| R3 | Require fresh authenticated evidence of the matching active private repository and exact unprotected default and fr-config branches, covering classic protection and rulesets. No stronger or unknown policy qualifies. Distinguish the specific private Free plan rules limitation from every other error. |
| R4 | Require explicit confirmation of the reviewed full commit. Fetch from the verified repository, compare with current authenticated tip, and execute/read only that immutable snapshot. No changed tip, local copy, replacement object, moving tracking ref, stale fetch, --no-fetch or previous positive cache is proof. Recheck on use including later passes and after revocation or policy change. |
| R5 | Apply this distinct authority consistently to executable profile fields, workflow and strategy overrides, candidate install, guarded CI settings, ops and guarded triage settings, including forge-only collection and guarded checkout actions. Preserve independent ops trust. Keep placement discovery, ordinary settings and non-executable defaults independent. |
| R6 | Preserve strict defaults, current enforced path, repo and stealth behavior. Only real enforcement authorizes quiet dispatch pins, triage.state_repo or writing the CI request label. Keep privacy checks, reserved labels, config PRs and all other independent requirements. Never report a grant as review. |
| R7 | Show the effective authority and exact authorized tip, how to inspect, revoke and recover from refusal, including missing permissions. Explain risk, prerequisites, independent movement and the limited guarantees of the separate fr artifact branch. |
| R8 | Prove behavior with disposable fixtures and an installed candidate scenario. No live grants, consumer probes or rollout, policy changes, tracker mutations outside the development PR, driver changes or dispatch. |

## Design

### Authority and lifecycle

Expose `fr settings trust` with inspect as the default, `--grant --expect <full SHA>` and `--revoke` as mutually exclusive actions. Inspection must never create a grant. Name the canonical target, active authority (enforcement, owner grant or neither), stored and observed commit, and what to do next; show no credentials. Permit removal even when online checks would fail. Grant only after checking the actual quiet switch at the nominated commit. Use a strict versioned record, a private directory and atomic owner-only file, no symlink or checkout redirection. This is a local user trust boundary, not a sandbox against processes already running as that user.

Use the canonical GitHub.com origin (or the independently identified GitHub.com reader and requested slug for clone-less triage), not declarations in profiles, ambient host selection, a URL redirect, or the PR checkout. Bootstrap protection independently of trusted fields, including during `_BUILDING_CLIENT`. Verify the user ID against personal ownership or a matching active admin membership of the owning organization. Read authenticated repository metadata (private visibility and private flag agree, not archived/disabled; default must be the actual product branch), stable identities and exact branches. Use GitHub's affirmative unprotected branch evidence covering both classic and rulesets plus consistent empty effective rules or the specifically recognized Free-plan rules 403. Require both branches. A missing rule, push permission, 404, generic 403, malformed or contradictory response, partial protection, auth, rate or transport failure never authorizes. Existing full enforcement needs no grant and no eligibility probes. No exception on other forges.

### Consumers

Keep `branch_protection`, `Enforced` and protection-only guards factual. Add a separate effective config decision with an immutable commit for owner access. Use it at the guarded bytes/export boundary, reading by commit rather than dereferencing a mutable ref after checking it. Reject stale/no-fetch proof even if an earlier read cached a tip. Keep existing refusal versus degraded/shipped behavior for absent or invalid trust and refuse unknown reads wherever execution now refuses. Do not let an authorized profile redirect a later protection or pin decision. Check positive decisions afresh rather than caching approval by slug. Do not revive stale guarded settings from earlier facts, prior passes, cached profiles or exported programs. Use current authorized content at effect time; refuse where provenance cannot be established.

Apply to `config/degraded.py` (profiles and `usable_bytes`), `config/protection.py` checked reads and execution refusal, `config/tip.py` exports, `run/ci_evidence.py` guarded settings, ops, verification, triage gate remaps, trusted authors and queue checks. Discover an authorized override from the snapshot even if absent in the local checkout. Select and parse the same bytes once, including in `verification/resolve.py`; no assertion on a second lookup after authority can change. Preserve workflow selection signatures and shipped order. A placement `--no-fetch` does not suppress a separate fresh policy and content read (including before placement discovery); when a guarded read itself skips fetching, deny owner authority before consulting any fetch cache. Test both a command with a warm cache and refusal of stale guarded bytes.

In `triage/collect.py` read guarded content at the authorized SHA even without a clone. Bind the actual parsed values to that authorization for the current pass. At the existing triage freshness boundary outside the driver, compare the collected values against that immutable configuration and verify the same authorization is still current at the action guard. A content comparison only to the mutable tracking ref or a fresh grant unrelated to the collected values is insufficient. Refuse unverifiable or replayed facts; test old facts after authorizing a different commit in the same process. Keep the existing driver unchanged.

Leave `read_declared_state_repo`, `ci_request` label mutation and dispatch pins enforcement-only. The grant cannot replace the pre-retirement settings sync check without `--expect`; preserve the explicit-confirmation path and the retired command's refusal. A missing grant must not introduce new network requirements to ordinary reads. No changes to branch creation, grants on the forge, config update PRs or placement logic.

### Operator guidance and proof

Document permissions, how to inspect the exact contents before authorizing, renewal and offline removal. Distinguish the shared `fr` log: no per-update PR, local vetting by `fr push` not other clients, separately enforced history protection prevents rewrites/deletion but not appended replacements or file deletions. It cannot grant config trust. Update covered pages and generated CLI reference and include a minor change fragment.

Exercise personal and organization owners, unauthorized parties, identity changes, transfers, malformed storage and self-grants, non-main defaults, classic/ruleset/partial protection, exact Free-plan vs generic failures, protected and unknown paths, no grant, movement, revocation, policy and visibility changes within one process, profile bootstrap, immutable consumer bytes and protected-only actions. Use synthetic forge responses, temporary homes and local remotes only. Include a candidate walk of the real CLI and consumers under `tests/scenarios/quiet-config-trust.sh` and wire it into scenario CI. Security, errors and tests reviews cover the complete change.

## Design shape

```text
config operation
  repo                         existing checkout policy
  actual enforcement           existing protected branch behavior
  protected-only action        refuse or ignore without enforcement
  quiet + local exact grant    verify current GitHub identity, policy and tip
    all match                  read only that commit; announce owner authority
  otherwise                    strict refusal or degraded view as before
fr artifact log                never an authority
```

## Verification

strategy: candidate

Use `tests: ci` for suite evidence. Run development checks and the installed candidate scenario in the devcontainer with disposable fixtures. The witnessed candidate walk also uses only disposable fixtures. No post-merge action or consumer rollout.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-quiet-config-trust--trust | `derio-net/super-fr` | `2026-12-quiet-config-trust--trust` | — |
