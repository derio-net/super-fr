---
fr_schema: 3
---
# Publish an epic without closing its parent

#2082, plan 2 of #1658. This run implements Design H of spec:2026-11-29-epics-architect, after #1820, with #1950's placement rules. The original requirement numbers below are retained. The epic file is authoritative. A child can be delivered independently: #1195 closed #1189 even though follow-ups were still open.

## Requirements

| ID | Requirement |
|----|-------------|
| R12 | `fr epic publish <slug>` previews every action and warns that abandoning a PR does not undo publication. Only `--yes` creates missing issues, saves and commits their numbers, attaches missing links and updates the index. Report created objects immediately; a retry after partial success must not duplicate them. Reject disabled issue writes, tracking none, stealth, closed or invalid epics, cross-repo epic members and unsafe writes before mutation. If IDs need saving, refuse on the product default branch or when branch safety is unknown, under quiet as well as repo. Complete IDs allow refresh without a file write. |
| R13 | `fr epic render <slug>` prints the bounded index without writing. Retain the first brief paragraph, authoritative file link, decision IDs and text, sub-feature IDs, issues and needs, open questions and non-goals, plus one machine line. Preserve all body text outside the block. Online `check` of a published epic and `publish` reject an index matching neither checkout nor authoritative ref, even with `--yes`; show the difference for explicit reconciliation. `check --offline` skips forge checks. |
| R14 | Both GitHub transports expose native attach, exhaustive child listing and parent lookup with repository-qualified identity and state, reusable without an epic or new facts. Unsupported forges create plain issues with explicit `Part of <parent>` references and report unchecked links, not failure. Never treat a failed supported read as unsupported or empty. |
| R15 | Online check refuses each charted child issue missing from the native links, reports extra children without refusing them, and checks one named or every live epic. Publishing attaches missing links without reparenting a child. |
| R16 | For any issue with open children, refuse direct closure including close-with-comment, use `Refs` instead of closing keywords in generated briefs, owed lines and active close-out instructions, and reject closing keywords in a live PR at deliver with a remedy naming the children. Unknown native state cannot authorize closure. Closing the final child never closes the parent automatically; explicit closure is then allowed subject to existing gates. |
| R17 | `fr run start --issue` and batch create/edit reject an issue with any children, even all closed, or a valid epic index from a trusted author. Identify children or index and direct the operator to a child. An untrusted marker alone cannot block admission. |

## Design shape

```text
publish: check policy, file and live state → preview → stop unless --yes
         for each missing ID, parent first: recover or create → persist before next action
         reconcile links → re-read and patch index
check:   compare owned block to checkout or authoritative render; compare native links
admit:   children or trusted index → refuse
close:   open children → Refs in generated text, refuse direct close and live keywords
```

## Design

### Independent decisions first

Add pure modules under `packages/fr/src/fr/epic/` and an issue-relationship model independent of epics. Use the existing `Epic` and `brief_first_paragraph`. The index runs from `<!-- fr-epic:<slug> -->` to `<!-- /fr-epic -->` on their own lines. Encode one `fr-epic-data` HTML comment containing base64 UTF-8 JSON `{slug, sub_features: [{id, issue, needs}]}` in file order. Use canonical same-repo issue references, null for unassigned issues. Validate the entire payload, including slug agreement, unique IDs and acyclic known dependencies, before treating it as data. Reject ambiguous, malformed, nested or foreign blocks; reserved markers must not be injectable through authored fields. An absent block is allowed for first publication only, never a successful live check of an epic with an issue. Compare the owned bytes only. If neither allowed render matches, show a bounded diff and require the operator to reconcile the file or restore a known block first. Never offer a force switch.

Plan actions from validated snapshots. Use exact issue identities, not titles. Fill only missing issue fields in the original text, preserving unrelated YAML, prose, formatting and line endings; parse the result again. Reject duplicate children, self-links, conflicting parents and unreadable relationships. Return missing and extra links separately. Keep the difference between any child (admission) and any open child (closure) explicit. Do not write a second lifecycle or change `closing_ref`.

A first publication means an issue with no index delimiters or data line at all, including a retry after the parent number landed but before the block did. Only `publish --yes` can initialize that absent block, after a preview naming the initialization. A removed block with no trace looks identical; initialization only appends and never replaces unmarked text. If a previously observed block disappears mid-operation, stop. A partial block is malformed, not absent.

### Integration after S4 lands and coordination is explicit

Recheck the union of the local three-dot diff and live #2080 paths before edits. Initial boundary: 425 paths at a64be175. Stop before phase 2 unless GitHub shows #2080 merged and separate operator coordination authorizing the affected paths has been recorded in the spec journal. Reconcile against the landed code first. No interim integration, stubs, live mutations or publication.

- Extend `GhClient`, `real_ghclient.py` (GraphQL) and `real_ghrestclient.py` (REST only) including host handling, pagination, absent parent versus failed read, permission failures and supported capability checks. Explicit unsupported paths for GitLab and Gitea. Register the attach write in the stealth guard, preview guard and forge-write tripwire. Use the existing client factory, `require_forge` for issues and no label changes. Test against transport fixtures, including later pages and non-epic reads for #1657.
- Classify the child and parent reads in `archive_preview.READS` and attach in `WRITES`. Unsupported means the adapter explicitly lacks the capability: report native checks unchecked, retain ordinary issue closure and still reject trusted epic indexes at admission. Plain references are not proof of native parentage. A failed GitHub read is never this exception.
- Wire `commands/epic_cmd.py` and the live checks beside the existing offline checks, keeping `fr.epic` independent of commands, Typer and console. Resolve paths through the layout. Under repo use the remote default branch for links and comparison and a path-only commit. Under quiet link to and compare against the fetched fr branch, persist via `fr.epic.root.commit_epic` with a source-content check under lock; never replay network mutations inside its retry. Stealth never publishes or leaks a tracking URL. A missing reference file for a new epic allows only the checkout render; a read failure is not absence. Before the first mutation when any ID is missing, require a known non-default attached product branch plus a clean committed epic (repo) or a readable unchanged fetched source (quiet). Persist each recovered or created ID in its own commit before the next creation or link.
- Preflight existing IDs, permissions, body boundaries, drift and relationship conflicts before any creation. Create the parent first then children; include a stable per-repo/slug/role identity marker on creation for recovery, not an editable title match. Reuse only a unique, trusted matching issue, never a PR; refuse ambiguous or incomplete discovery and stop on an uncertain create until reconciled. Persist acknowledged numbers before dependent writes; report identities on failure. Re-read state on retry and before body edits, retaining fresh author text and refusing conflicting changes. On unsupported forges ensure an explicit parent line once even for existing children, never overwrite conflicting parent text. Verify the resulting links and block. No rollback by deleting issues.
- Apply the same native read to both GitHub close methods before side effects, covering `gh.py`, apply, tracker transition, debt, journal discharge, undispatch and gate tracker paths. Check the existing triage intake author trust rule and validated index at run and batch admission before writes. Read live relationships for the target issues at the command boundary, not by extending the facts schema. Pass the decision to pure brief and PR writers, including `triage/batch_dispatch.py`, `commands/journal_cmd.py`, `record/pr_body.py`'s held map and `run/deliver.py`'s required and forbidden references. Normalize local, qualified and URL forms with the existing GitHub keyword reader, including full and minimal bodies. Apply the rule to surviving close-out instructions, tracker closure and trust checks; preserve other holds. No collected archive PR path: S4's `triage/batch_closeout.py` uses in-process placement close-out.
- Preflight every caller before its first close-related write, including comments in journal and undispatch, done labels in tracker transition, and the REST comment before closing. Guard the transports as well. Suppress unsafe close commands from `acceptance/walks.py` and journal guidance. At deliver check every `closing_refs(as_github=True)` result against origin identity and live children independently of matrix presence, narrowings and their early returns. Recheck the landed S4 tree for removal of collected PR writers: if still active, guard their plan lines, body and trust reader together; never restore a removed writer.
- Coordinate shared fakes, REST fixtures, command and run tests, batch and close-out coverage, `tests/scenarios/epics.sh`, `epics-quiet.sh`, scenario registration, guard tripwires, `docs/epics.md`, generated CLI reference and covered pages; add a minor change fragment. No #2083 facts, board or historical PR changes; no #2084 skill or conversion. Keep #1658 open.

## Verification

strategy: candidate
gate: developer

Amend existing rows without claiming completion. Extend today's offline `tests/scenarios/epics.sh` with a fixture forge that records issue create/edit/close and native attach/list/parent reads. The installed candidate must publish twice without duplicates, recover from an interrupted write, reject drift and a missing link, reject a parent keyword and close the final child without closing its parent. Run in an authorized protected checkout before delivery. This private mirror cannot attest configuration protection. No production walk here: `epic-forge-live` remains with plan 4.

## Test Plan

- Pre-merge, `epic-issue-index`: render and decode, preserve author bytes, accept both reference renders, reject missing/malformed/third versions, offline skip, preview, disabled and placement restrictions, repeated publish and failure recovery at each write.
- Pre-merge, `epic-sub-issues`: both transports, pagination, permission and read errors, missing and extra children, conflicting parents, unsupported fallback and idempotent retry.
- Pre-merge, `epic-close-invariant`: reproduce #1195's qualified closing line with #1189 open and #1191–#1193 outstanding. Ship a child, reject direct and keyword closes, check generated references, trusted versus forged admission, close the last child without closing its parent, then allow an explicit close but still reject parent membership.

- Pre-merge, `epic-publication-recovery`: inject a failure after creation but before ID persistence and before first index, retry without duplicating an issue or losing author text, refuse ambiguous adoption. Test zero writes on unsafe branches and dirty sources.
- Also exercise close-with-comment and done-label refusals before side effects, close instructions, no matrix or narrowings, full/minimal PRs, and unsupported unchecked closures.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-epic-forge-2082--epic-forge | `derio-net/super-fr` | `2026-12-epic-forge-2082--epic-forge` | — |
