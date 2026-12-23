<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-station-bindings--stations

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-23T05:49:17+00:00 lens=security step=plan -->
### lens-security-1 · lens · stations.yaml selects which access a session gets, and its guard is new code

<!-- fr:journal kind=discovery scope=plan id=stations-text-standin created=2026-12-23T06:24:45+00:00 phase=1 -->
### stations-text-standin · discovery · usable_text reads `repo` and the unprotected presence test through one private stand-in for ConfigSpace.text (phase 1)

origin/main does not have `ConfigSpace.text` yet (PR #2196). `fr.config.degraded._space_text` is its copy minus
`_require_whole_clone`: under `repo` it reads the checkout's file, and with no configuration checkout it reads the
last fetched branch. Taking #2196 is a one-place change: replace `_space_text(space, name)` with `space.text(name)`.
Until then R3's last clause (a `repo` clone that may lack the branch holding the file refuses, #2010) is not enforced
for `.fr/stations.yaml`; it arrives with that merge, which the operator scheduled before deliver (q-base-2010).

<!-- fr:journal kind=discovery scope=plan id=stations-absent-branch-fixtures created=2026-12-23T06:24:45+00:00 phase=1 -->
### stations-absent-branch-fixtures · discovery · A quiet configuration branch known to be absent exists only in S1's transition window (phase 1)

Past fr 9.2 the quiet switch lives only on `fr-config`, so a quiet checkout with no `fr-config` is not quiet. The
unit tests for "branch known absent" and "never fetched, origin cannot answer" are marked `s1_open`, as
test_config_degraded.py's are. The stations-guarded scenario proves the absent branch with a stealth workspace
whose configuration clone is not there (`_origin_lacks_branch` answers absent), which the installed candidate
can reach.

<!-- fr:journal kind=discovery scope=plan id=stations-unprotected-presence created=2026-12-23T06:24:45+00:00 phase=1 -->
### stations-unprotected-presence · discovery · On an unprotected branch the ignored line is said even when the presence test cannot tell (phase 1)

With protection read as not enforced, the answer is the shipped stations whatever the file holds. When the presence
test itself fails (no fetched tip to read), `usable_text` still says the ignored line rather than refusing: the
answer is known, only the message's premise is not. Every other cannot-tell case (fetch, protection read, git or
decode failure on the tip, the grant read) refuses.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-23T06:24:45+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

scenarios, the operator page, generated tables and acceptance rows only: no production code was written in this task, so there was nothing to clean

<!-- fr:journal kind=finding scope=plan id=round-finding-1 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-1 · finding [open] (reviewer: in scope) · Under stealth a missing configuration clone reads as no configuration branch (phase 1)

usable_text used _origin_lacks_branch, which answers True as soon as the stealth clone is absent locally, so a protected stations.yaml was silently replaced by the shipped one. The scenario asserted it. (Raised as p1-r1 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-2 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-2 · finding [open] (reviewer: in scope) · On an unprotected branch the presence test reads the worktree, not the branch (phase 1)

A worktree behind the fetched branch ignored the branch's file without saying so; an uncommitted copy was reported as on the branch. (Raised as p1-r2 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-3 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-3 · finding [open] (reviewer: in scope) · YAML constructor errors escape the parser as a traceback with exit 1 (phase 1)

A bad date, `!!int x`, `!!timestamp foo` and deep nesting raise ValueError, AttributeError or RecursionError, not YAMLError. (Raised as p1-r3 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-4 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-4 · finding [open] (reviewer: in scope) · Unusable profile declarations crash fr hosts check with exit 1 (phase 1)

A non-mapping or non-UTF-8 .fr/profiles.yaml gave a traceback; R9 requires exit 2 with the file named. (Raised as p1-r4 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-5 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-5 · finding [open] (reviewer: in scope) · runner_facts crashes on a property and reads an instance-set capabilities as empty (phase 1)

One badly declared runner aborted or falsified the whole check. (Raised as p1-r5 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-6 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-6 · finding [open] (reviewer: in scope) · Only the first profile problem and the first bad reach entry are reported (phase 1)

R6 requires every problem of every binding in one run. (Raised as p1-r6 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-7 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-7 · finding [open] (reviewer: in scope) · The Space pattern refuses real repos and branches and accepts invalid ones (phase 1)

derio-net/.github and a branch with + were refused; `x/` and `a..b` were accepted. (Raised as p1-r7 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-8 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-8 · finding [open] (reviewer: in scope) · Spaces are compared in two different ways (phase 1)

The check ignored the case of a branch; the host file's own validation compared the repo's case exactly. (Raised as p1-r8 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-9 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-9 · finding [open] (reviewer: in scope) · A key that is not text is reported under a false field name (phase 1)

`stations: {on: {}}` was reported as `stations#2`. (Raised as p1-r9 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-10 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-10 · finding [open] (reviewer: in scope) · The stealth space name has no test that can fail (phase 1)

The test replaced space_name itself. (Raised as p1-r10 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-11 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-11 · finding [open] (reviewer: in scope) · docs/stations.md says fr settings paths prints where the stations file lives, and it does not (phase 1)

The command names no stations file. (Raised as p1-r11 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-12 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-12 · finding [open] (reviewer: in scope) · read_profiles reads a missing stealth configuration clone as no declarations (phase 1)

With the stealth configuration clone gone, fetch_tip raises, _origin_lacks_branch answers True without asking the tracking repo, and the profile declarations read as empty: secrets, ops and forge settings vanish silently although the branch may exist (packages/fr/src/fr/config/degraded.py, read_profiles). usable_text's _branch_known_absent asks the tracking repo and is the shape of the fix. (Raised as p1-r12 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-13 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-13 · finding [open] (reviewer: in scope) · stations.yaml is missing from QUIET_FILES (phase 1)

fr placement move --to quiet left the repo's stations file behind, so the shipped stations applied after the move. (Raised as p1-r13 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-14 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-14 · finding [open] (reviewer: in scope) · fr says it ignored a stations file that may not exist (phase 1)

With the branch unreadable locally fr printed the ignoring line, and the stealth scenario asserted it. (Raised as p1-r14 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-15 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-15 · finding [open] (reviewer: in scope) · A RecursionError still escapes as a traceback with exit 1 (phase 1)

A self-referencing alias in either file, or a deeply nested profiles.yaml. (Raised as p1-r15 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-16 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-16 · finding [open] (reviewer: in scope) · spaces: [] on a binding silently turns it off (phase 1)

It was accepted, applied nowhere, and none of its problems were checked. (Raised as p1-r16 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-17 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-17 · finding [open] (reviewer: in scope) · The owner-grant page does not say a grant covers the stations file (phase 1)

docs/merge-protection.md lists what a grant covers. (Raised as p1-r17 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-18 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-18 · finding [open] (reviewer: in scope) · docs/stations.md says an owner's grant works under stealth (phase 1)

Grants apply only under quiet. (Raised as p1-r18 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-19 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-19 · finding [open] (reviewer: in scope) · docs/explainers/fr-isolation.md omits the stations file from its grant and fallback lists (phase 1)

Its new stamp also said the page has no such list. (Raised as p1-r19 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-20 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-20 · finding [open] (reviewer: in scope) · reach: accepts an IPv6 zone id (phase 1)

[::1%*]:22 and [fe80::1%eth0]:22 passed as well-formed. (Raised as p1-r20 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-21 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-21 · finding [open] (reviewer: in scope) · docs/stations.md says any fresh clone or CI gets the same answer (phase 1)

A shallow or one-branch clone without the file exits 2. (Raised as p1-r21 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-22 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-22 · finding [open] (reviewer: in scope) · A shallow clone of a quiet repo resolves as repo, so guarded files in the product checkout are read unguarded (phase 1)

A quiet repo cloned with --depth 1 has no origin/fr-config, so the placement resolver answers repo. A product-side .fr/stations.yaml (or workflow shape, or strategy) is then read with no guard and nothing is said. ConfigSpace.text refuses only when the file is absent. Fix once in the placement resolver for every guarded kind. (Raised as p1-r22 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-24 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-24 · finding [open] (reviewer: in scope) · A local origin is reported as a forge space (phase 1)

../example-org/demo.git matched example-org/demo in a host's spaces. (Raised as p1-r24 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-25 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-25 · finding [open] (reviewer: in scope) · An insteadOf origin gets the wrong space, or none (phase 1)

The fix of p1-r24 read the raw remote.origin.url; its bindings were skipped instead of refused. (Raised as p1-r25 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-26 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-26 · finding [open] (reviewer: in scope) · Under stealth with a local tracking repo the report blames the origin (phase 1)

Only the stated reason was wrong. (Raised as p1-r26 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=round-finding-23 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=in -->
### round-finding-23 · finding [open] (reviewer: in scope) · The clone paragraph promises exit 2 for a clone fr cannot detect (phase 1)

A full clone with the default refspec that ran only git fetch origin main gets the shipped stations silently. (Raised as p1-r23 in an earlier review round.)

<!-- fr:journal kind=finding scope=plan id=p1-r27 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=out -->
### p1-r27 · finding [open] (reviewer: out of scope) · usable_bytes and profiles_config read product-side workflows, strategies and profiles unguarded in a partial clone of a quiet repo (phase 1)

A quiet repo whose main still holds .fr/workflows/<name>.yaml or .fr/profiles.yaml, cloned with --single-branch or --depth 1, resolves as repo, so both files are used with no guard and nothing is said. packages/fr/src/fr/config/degraded.py usable_bytes, packages/fr/src/fr/isolation/types.py profiles_config. Fix: ConfigSpace.require_whole_clone before the read, only when the file exists for usable_bytes, so shipped shapes still resolve in a shallow CI clone.

<!-- fr:journal kind=finding scope=plan id=p1-r28 created=2026-12-23T07:54:58+00:00 phase=1 state=open review_scope=out -->
### p1-r28 · finding [open] (reviewer: out of scope) · fr services shows default services when the stealth configuration clone is missing (phase 1)

packages/fr/src/fr/services/resolve.py _read_config returns None before read_profiles(unknown_ok=True) can say 'protection unknown'. Fix: return early only when the branch is known to be absent.

<!-- fr:journal kind=decision scope=plan id=presence-at-the-ref created=2026-12-23T07:54:58+00:00 phase=1 -->
### presence-at-the-ref · decision · On an unprotected branch the file's presence is read at the fetched ref, not through ConfigSpace.text (phase 1)

The spec's Design names ConfigSpace.text as that presence test. It reads the configuration checkout first, which can be behind the branch (p1-r2), so usable_text asks at_default. ConfigSpace.text stays the read under `repo` once #2196 lands. R3 is unchanged.

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-12-23T07:54:58+00:00 phase=1 lens=errors step=review-phase -->
### lens-errors-1 · lens · the phase review found three inputs that left the check with a traceback and the exit code of a refusal (phase 1)

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-23T07:54:58+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 26 findings of earlier rounds fixed, 2 out of scope in the last (phase 1)

Ten independent reviewers over nine rounds, each on the tree the last fixes left; a fix voids the review ticket, so every round is a fresh one. Their findings p1-r1 to p1-r26 are journaled here as round-finding-1 to round-finding-26 and are fixed. Two of them (12 and 22) were first tagged out of scope; StationsScopeReview disagreed with evidence and they were fixed. The last reviewer, StationsReviewP1i, found nothing in scope and two gaps this change did not cause: p1-r27 and p1-r28.

<!-- fr:journal kind=finding scope=plan id=round-finding-1-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-1 -->
### round-finding-1-resolved · finding [fixed] · resolves round-finding-1: Under stealth a missing configuration clone reads as no configuration branch (phase 1)

_branch_known_absent asks the tracking repo when the clone is gone; an unreachable one refuses. Unit tests for present, absent and unreachable; the scenario covers the clone gone with the branch there and not there.

<!-- fr:journal kind=finding scope=plan id=round-finding-2-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-2 -->
### round-finding-2-resolved · finding [fixed] · resolves round-finding-2: On an unprotected branch the presence test reads the worktree, not the branch (phase 1)

Presence is read at the fetched ref; a copy only in the checkout is said to be unreviewed. Two tests.

<!-- fr:journal kind=finding scope=plan id=round-finding-3-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-3 -->
### round-finding-3-resolved · finding [fixed] · resolves round-finding-3: YAML constructor errors escape the parser as a traceback with exit 1 (phase 1)

_parse turns every constructor error into a StationsError naming the file. Five values tested.

<!-- fr:journal kind=finding scope=plan id=round-finding-4-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-4 -->
### round-finding-4-resolved · finding [fixed] · resolves round-finding-4: Unusable profile declarations crash fr hosts check with exit 1 (phase 1)

_declarations exits 2 naming .fr/profiles.yaml. Four files tested.

<!-- fr:journal kind=finding scope=plan id=round-finding-5-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-5 -->
### round-finding-5-resolved · finding [fixed] · resolves round-finding-5: runner_facts crashes on a property and reads an instance-set capabilities as empty (phase 1)

A runner whose attribute is not a set on the class is a RunnerLoadError naming it; protocols.py says to declare it on the class. Two tests.

<!-- fr:journal kind=finding scope=plan id=round-finding-6-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-6 -->
### round-finding-6-resolved · finding [fixed] · resolves round-finding-6: Only the first profile problem and the first bad reach entry are reported (phase 1)

_profile returns every problem and reach_problem names every bad entry. One test.

<!-- fr:journal kind=finding scope=plan id=round-finding-7-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-7 -->
### round-finding-7-resolved · finding [fixed] · resolves round-finding-7: The Space pattern refuses real repos and branches and accepts invalid ones (phase 1)

The repo part may start with a dot, `.` and `..` are refused, and the branch passes unsafe_branch. GitLab subgroups are accepted too. Tests both ways.

<!-- fr:journal kind=finding scope=plan id=round-finding-8-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-8 -->
### round-finding-8-resolved · finding [fixed] · resolves round-finding-8: Spaces are compared in two different ways (phase 1)

One same_space: the repo ignores case, the branch does not. Used in the check and the file's validation. Two tests.

<!-- fr:journal kind=finding scope=plan id=round-finding-9-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-9 -->
### round-finding-9-resolved · finding [fixed] · resolves round-finding-9: A key that is not text is reported under a false field name (phase 1)

A key that is not text is refused before validation, named as it reads, with `quote it`. Two tests.

<!-- fr:journal kind=finding scope=plan id=round-finding-10-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-10 -->
### round-finding-10-resolved · finding [fixed] · resolves round-finding-10: The stealth space name has no test that can fail (phase 1)

space_name is tested on scp, https and local tracking refs.

<!-- fr:journal kind=finding scope=plan id=round-finding-11-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-11 -->
### round-finding-11-resolved · finding [fixed] · resolves round-finding-11: docs/stations.md says fr settings paths prints where the stations file lives, and it does not (phase 1)

The sentence is gone; the page names the place under each placement.

<!-- fr:journal kind=finding scope=plan id=round-finding-12-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-12 -->
### round-finding-12-resolved · finding [fixed] · resolves round-finding-12: read_profiles reads a missing stealth configuration clone as no declarations (phase 1)

_origin_lacks_branch asks the tracking repo when the stealth clone is gone, and one that cannot answer is not 'absent'. Tests for read_profiles and usable_text; the scenario covers the clone gone with the branch there and not there.

<!-- fr:journal kind=finding scope=plan id=round-finding-13-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-13 -->
### round-finding-13-resolved · finding [fixed] · resolves round-finding-13: stations.yaml is missing from QUIET_FILES (phase 1)

stations.yaml is in QUIET_FILES, and a test holds that the mover carries every SPACE_FILES name but the switch.

<!-- fr:journal kind=finding scope=plan id=round-finding-14-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-14 -->
### round-finding-14-resolved · finding [fixed] · resolves round-finding-14: fr says it ignored a stations file that may not exist (phase 1)

fr says it cannot tell what the branch holds and why it is not trusted; unit test and scenario corrected.

<!-- fr:journal kind=finding scope=plan id=round-finding-15-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-15 -->
### round-finding-15-resolved · finding [fixed] · resolves round-finding-15: A RecursionError still escapes as a traceback with exit 1 (phase 1)

Both reads turn it into a named exit 2. Two tests.

<!-- fr:journal kind=finding scope=plan id=round-finding-16-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-16 -->
### round-finding-16-resolved · finding [fixed] · resolves round-finding-16: spaces: [] on a binding silently turns it off (phase 1)

At least one space is required. One test.

<!-- fr:journal kind=finding scope=plan id=round-finding-17-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-17 -->
### round-finding-17-resolved · finding [fixed] · resolves round-finding-17: The owner-grant page does not say a grant covers the stations file (phase 1)

The page names the stations file.

<!-- fr:journal kind=finding scope=plan id=round-finding-18-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-18 -->
### round-finding-18-resolved · finding [fixed] · resolves round-finding-18: docs/stations.md says an owner's grant works under stealth (phase 1)

The page and the usable_text docstring say under quiet.

<!-- fr:journal kind=finding scope=plan id=round-finding-19-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-19 -->
### round-finding-19-resolved · finding [fixed] · resolves round-finding-19: docs/explainers/fr-isolation.md omits the stations file from its grant and fallback lists (phase 1)

Both sentences and the stamp are corrected.

<!-- fr:journal kind=finding scope=plan id=round-finding-20-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-20 -->
### round-finding-20-resolved · finding [fixed] · resolves round-finding-20: reach: accepts an IPv6 zone id (phase 1)

A host holding % is refused. Two tests.

<!-- fr:journal kind=finding scope=plan id=round-finding-21-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-21 -->
### round-finding-21-resolved · finding [fixed] · resolves round-finding-21: docs/stations.md says any fresh clone or CI gets the same answer (phase 1)

The page says which clones refuse, and the CI setting that avoids it.

<!-- fr:journal kind=finding scope=plan id=round-finding-24-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-24 -->
### round-finding-24-resolved · finding [fixed] · resolves round-finding-24: A local origin is reported as a forge space (phase 1)

A relative, absolute or file:// origin names no space. Three origins tested.

<!-- fr:journal kind=finding scope=plan id=round-finding-25-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-25 -->
### round-finding-25-resolved · finding [fixed] · resolves round-finding-25: An insteadOf origin gets the wrong space, or none (phase 1)

space_name asks git remote get-url origin. Two insteadOf origins tested.

<!-- fr:journal kind=finding scope=plan id=round-finding-26-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-26 -->
### round-finding-26-resolved · finding [fixed] · resolves round-finding-26: Under stealth with a local tracking repo the report blames the origin (phase 1)

One wording, true of both remotes, used in both places. One test.

<!-- fr:journal kind=finding scope=plan id=round-finding-23-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-23 -->
### round-finding-23-resolved · finding [fixed] · resolves round-finding-23: The clone paragraph promises exit 2 for a clone fr cannot detect (phase 1)

The page describes the clone by how it is configured and names the one clone fr cannot detect.

<!-- fr:journal kind=finding scope=plan id=round-finding-22-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=fixed resolves=round-finding-22 -->
### round-finding-22-resolved · finding [fixed] · resolves round-finding-22: A shallow clone of a quiet repo resolves as repo, so guarded files in the product checkout are read unguarded (phase 1)

usable_text checks the whole clone whether or not the file is there. Four clones tested. The other guarded reads are p1-r27.

<!-- fr:journal kind=finding scope=plan id=p1-r27-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=open resolves=p1-r27 out_of_scope=true -->
### p1-r27-resolved · finding [out-of-scope] · resolves p1-r27: usable_bytes and profiles_config read product-side workflows, strategies and profiles unguarded in a partial clone of a quiet repo (phase 1)

Both reads predate this branch and R3 covers the stations file only. A fix makes shallow CI checkouts of repos with their own workflow refuse, so it needs its own decision.

<!-- fr:journal kind=finding scope=plan id=p1-r28-resolved created=2026-12-23T07:54:58+00:00 phase=1 state=open resolves=p1-r28 out_of_scope=true -->
### p1-r28-resolved · finding [out-of-scope] · resolves p1-r28: fr services shows default services when the stealth configuration clone is missing (phase 1)

fr/services is not touched here and hid the missing clone before this change too.

<!-- fr:journal kind=finding scope=plan id=lens-finding-docs-1 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-docs-1 · finding [open] (reviewer: in scope) · docs/stations.md said things the code does not do

Across rounds 1 to 5: the page's stations and host examples refused each other; exit 2 without a host file was missing; the shallow-clone, partial-clone and remote-name sentences did not name their placement; the missing stealth clone and what fr validate artifacts reads were stated wrongly; the fr hosts help text and the runner contract on two pages were behind the code.

<!-- fr:journal kind=finding scope=plan id=lens-finding-errors-1 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-errors-1 · finding [open] (reviewer: in scope) · A profiles: that is not a mapping hid a malformed reach:

The check read no declarations and said nothing.

<!-- fr:journal kind=finding scope=plan id=lens-finding-errors-2 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-errors-2 · finding [open] (reviewer: in scope) · Failures lost their cause or their remedy

A missing stealth clone named no command, two refusals dropped the exception text, a failed git remote or git remote get-url read as no remote, and a file ignored under an owner's grant was not mentioned.

<!-- fr:journal kind=finding scope=plan id=lens-finding-errors-3 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-errors-3 · finding [open] (reviewer: in scope) · A repeated key or an unreadable value was refused without its line

With several bindings the bare key does not locate the mistake.

<!-- fr:journal kind=finding scope=plan id=lens-finding-errors-4 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-errors-4 · finding [open] (reviewer: in scope) · The missing-clone hint printed a masked tracking URL that names another clone

Following it failed for ssh://git@ and could lead to moving a healthy clone away.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-1 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-security-1 · finding [open] (reviewer: in scope) · A clone whose remote is not called origin skipped the refusal

Under repo the unreviewed checkout copy was then used; a global remote.origin.* setting did the same.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-2 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-security-2 · finding [open] (reviewer: in scope) · A YAML alias bomb hung the check

The walk for keys that are not text visited every alias again.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-3 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-security-3 · finding [open] (reviewer: in scope) · The report printed bidirectional control characters

Only C0 and C1 characters were escaped.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-4 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-security-4 · finding [open] (reviewer: in scope) · A tracking ref in a checkout's .fr-isolation could run a command through git

--upload-pack=<cmd> as the repo reached git ls-remote, which this change newly calls when the stealth clone is missing; ./--upload-pack= reached git clone.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-5 created=2026-12-23T08:57:06+00:00 state=open review_scope=in -->
### lens-finding-security-5 · finding [open] (reviewer: in scope) · A refusal printed the token of the tracking URL

The URL and git's own error text were printed raw in _remote_has.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-23T08:57:06+00:00 state=open review_scope=out -->
### l-errors-r1 · finding [open] (reviewer: out of scope) · ops_profiles hides a failed profile read, so fr ops apply says it is not inside an ops profile

packages/fr/src/fr/ops/profile.py:25 catches every exception and answers []. In a real ops container with an unreadable profiles.yaml or a failed protection read, _require_ops_profile sends the operator to build the workspace they are in, and fr ops gate says no profile is declared ops: true. Fix: let the read error reach _require_ops_profile and _profile, which refuse with the cause as _ops_profiles in ops_gate_cmd.py already does; fr ops status warns with it.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-23T08:57:06+00:00 state=open review_scope=out -->
### l-security-r1 · finding [open] (reviewer: out of scope) · read_profiles prints dropped profile keys raw, so an unprotected fr-config can send terminal escape sequences

packages/fr/src/fr/config/degraded.py: _say prints the key names collected by degrade_profiles unescaped. validate_profiles puts profile names into its messages raw too. Fix: escape fr.forge_body.hidden characters inside _say and where fr validate artifacts prints, as hosts_cmd._clean does.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-23T08:57:06+00:00 state=open review_scope=out -->
### l-security-r2 · finding [open] (reviewer: out of scope) · Older refusals print a remote URL or git's stderr unredacted, so a token can reach a log

packages/fr/src/fr/config/protection.py _fetch and _check_origin, and packages/fr/src/fr/placement/stealth.py check_reachable and the fetch and clone refusals. Fix: redact_url on the URL and fr.debt.render.redact on git's text, as _remote_has now does, and a redacted display form of StealthRef.

<!-- fr:journal kind=review scope=plan id=lens-review-stations created=2026-12-23T08:57:06+00:00 -->
### lens-review-stations · review · Lens review: docs-accuracy, errors and security over the whole diff

Seven rounds, each by three fresh reviewers on the tree the last fixes left. Rounds 1 to 5 raised the lens-finding-* entries, all fixed; rounds 6 and 7 raised nothing in scope. Round 7 repeated round 6 on the same commit, because fr could not observe reviewers that one omp call started together.

```review-lens
lens: docs-accuracy
examined: docs/stations.md, docs/merge-protection.md, docs/reference/dispatch-lifecycle.md, docs/reference/cli.md, docs/explainers/fr-dispatch.md, docs/explainers/fr-isolation.md, docs/herdr-control-sessions.md, README.md, AGENTS.md, .claude/rules/artifact-versioning.md, plugins/super-fr/defaults/stations/stations.yaml, packages/fr/src/fr/defaults/README.md, packages/fr/src/fr/stations/model.py, packages/fr/src/fr/stations/reach.py, packages/fr/src/fr/stations/resolve.py, packages/fr/src/fr/stations/check.py, packages/fr/src/fr/commands/hosts_cmd.py, packages/fr/src/fr/config/degraded.py, packages/fr/src/fr/config/space.py, packages/fr/src/fr/config/protection.py, packages/fr/src/fr/config/migrate.py, packages/fr/src/fr/artifacts/structure.py, packages/fr-dispatch/src/fr_dispatch/registry.py, packages/fr-dispatch/src/fr_dispatch/protocols.py, packages/fr-herdr/src/fr_herdr/runner.py, packages/fr-herdr/src/fr_herdr/hc_runner.py, packages/fr-claude-cloud/src/fr_claude_cloud/runner.py
```

```review-findings
none
```

```review-lens
lens: errors
examined: packages/fr/src/fr/commands/hosts_cmd.py, packages/fr/src/fr/stations/check.py, packages/fr/src/fr/stations/model.py, packages/fr/src/fr/stations/reach.py, packages/fr/src/fr/stations/resolve.py, packages/fr/src/fr/config/degraded.py, packages/fr/src/fr/config/protection.py, packages/fr/src/fr/config/space.py, packages/fr/src/fr/placement/stealth.py, packages/fr/src/fr/artifacts/structure.py, packages/fr-dispatch/src/fr_dispatch/registry.py, docs/stations.md, tests/scenarios/stations-guarded.sh, tests/unit/test_stations_resolve.py
```

```review-findings
l-errors-r1 | out | ops_profiles (packages/fr/src/fr/ops/profile.py:25-28) turns every failed profile read into [], so fr ops apply in a real ops container says "not inside an ops profile" and hides the cause; the catch-all predates this change
```

```review-lens
lens: security
examined: packages/fr/src/fr/config/degraded.py, packages/fr/src/fr/config/space.py, packages/fr/src/fr/config/protection.py, packages/fr/src/fr/config/migrate.py, packages/fr/src/fr/placement/stealth.py, packages/fr/src/fr/placement/modes.py, packages/fr/src/fr/stations/model.py, packages/fr/src/fr/stations/reach.py, packages/fr/src/fr/stations/resolve.py, packages/fr/src/fr/stations/check.py, packages/fr/src/fr/commands/hosts_cmd.py, packages/fr/src/fr/_shipped.py, packages/fr/src/fr/artifacts/structure.py, packages/fr/src/fr/artifacts/trigger.py, packages/fr/src/fr/cli.py, packages/fr/src/fr/defaults/stations/stations.yaml, packages/fr-dispatch/src/fr_dispatch/registry.py, packages/fr-dispatch/src/fr_dispatch/protocols.py, packages/fr-herdr/src/fr_herdr/runner.py, packages/fr-herdr/src/fr_herdr/hc_runner.py, packages/fr-claude-cloud/src/fr_claude_cloud/runner.py, plugins/super-fr/defaults/stations/stations.yaml, scripts/sync-defaults-data.py, docs/stations.md, docs/merge-protection.md, docs/explainers/fr-isolation.md, tests/scenarios/hosts-check.sh, tests/scenarios/stations-guarded.sh
```

```review-findings
l-security-r1 | out | read_profiles prints dropped profile keys raw (config/degraded.py:335), so an unprotected fr-config can send terminal escape sequences; escape hidden characters in _say
l-security-r2 | out | _fetch and _check_origin (config/protection.py:558, :528) and check_reachable (placement/stealth.py:203) print git's stderr or the remote URL unredacted, so a token in a remote URL reaches the log; apply redact and redact_url as _remote_has does
```

<!-- fr:journal kind=finding scope=plan id=lens-finding-docs-1-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-docs-1 -->
### lens-finding-docs-1-resolved · finding [fixed] · resolves lens-finding-docs-1: docs/stations.md said things the code does not do

Each sentence corrected against the code; the last docs round returned none.

<!-- fr:journal kind=finding scope=plan id=lens-finding-errors-1-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-errors-1 -->
### lens-finding-errors-1-resolved · finding [fixed] · resolves lens-finding-errors-1: A profiles: that is not a mapping hid a malformed reach:

The check exits 2 and names .fr/profiles.yaml.

<!-- fr:journal kind=finding scope=plan id=lens-finding-errors-2-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-errors-2 -->
### lens-finding-errors-2-resolved · finding [fixed] · resolves lens-finding-errors-2: Failures lost their cause or their remedy

Every one says why; a git failure refuses. Tested.

<!-- fr:journal kind=finding scope=plan id=lens-finding-errors-3-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-errors-3 -->
### lens-finding-errors-3-resolved · finding [fixed] · resolves lens-finding-errors-3: A repeated key or an unreadable value was refused without its line

The parser keeps the YAML mark and prints the line. Three inputs tested.

<!-- fr:journal kind=finding scope=plan id=lens-finding-errors-4-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-errors-4 -->
### lens-finding-errors-4-resolved · finding [fixed] · resolves lens-finding-errors-4: The missing-clone hint printed a masked tracking URL that names another clone

The hint names tracking.ref in the workspace's .fr-isolation.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-1-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-security-1 -->
### lens-finding-security-1-resolved · finding [fixed] · resolves lens-finding-security-1: A clone whose remote is not called origin skipped the refusal

require_whole_clone decides by remotes that have a URL and refuses when git cannot say. Tested.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-2-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-security-2 -->
### lens-finding-security-2-resolved · finding [fixed] · resolves lens-finding-security-2: A YAML alias bomb hung the check

Each container is read once. Tested.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-3-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-security-3 -->
### lens-finding-security-3-resolved · finding [fixed] · resolves lens-finding-security-3: The report printed bidirectional control characters

The report uses fr's one definition of hidden characters.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-4-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-security-4 -->
### lens-finding-security-4-resolved · finding [fixed] · resolves lens-finding-security-4: A tracking ref in a checkout's .fr-isolation could run a command through git

parse_ref refuses a leading dash and every ls-remote and the clone pass --. Two tests, each seen to fail without its fix.

<!-- fr:journal kind=finding scope=plan id=lens-finding-security-5-resolved created=2026-12-23T08:57:06+00:00 state=fixed resolves=lens-finding-security-5 -->
### lens-finding-security-5-resolved · finding [fixed] · resolves lens-finding-security-5: A refusal printed the token of the tracking URL

Both are redacted. Tested.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-23T08:57:06+00:00 state=open resolves=l-errors-r1 out_of_scope=true -->
### l-errors-r1-resolved · finding [out-of-scope] · resolves l-errors-r1: ops_profiles hides a failed profile read, so fr ops apply says it is not inside an ops profile

The catch-all is identical at the base commit and fr/ops is not touched here.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-23T08:57:06+00:00 state=open resolves=l-security-r1 out_of_scope=true -->
### l-security-r1-resolved · finding [out-of-scope] · resolves l-security-r1: read_profiles prints dropped profile keys raw, so an unprotected fr-config can send terminal escape sequences

The key list and _say are unchanged by this branch.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-23T08:57:06+00:00 state=open resolves=l-security-r2 out_of_scope=true -->
### l-security-r2-resolved · finding [out-of-scope] · resolves l-security-r2: Older refusals print a remote URL or git's stderr unredacted, so a token can reach a log

These messages predate the branch; the one the feature newly depends on is redacted.

<!-- fr:journal kind=finding scope=plan id=p1-r27-resolved-2 created=2026-12-23T08:58:13+00:00 phase=1 state=open resolves=p1-r27 tracked_by=https://github.com/derio-net/super-fr/issues/2202 -->
### p1-r27-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2202] · resolves p1-r27: usable_bytes and profiles_config read product-side workflows, strategies and profiles unguarded in a partial clone of a quiet repo (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2202.

<!-- fr:journal kind=finding scope=plan id=p1-r28-resolved-2 created=2026-12-23T08:58:13+00:00 phase=1 state=open resolves=p1-r28 tracked_by=https://github.com/derio-net/super-fr/issues/2203 -->
### p1-r28-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2203] · resolves p1-r28: fr services shows default services when the stealth configuration clone is missing (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2203.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved-2 created=2026-12-23T08:58:13+00:00 state=open resolves=l-errors-r1 tracked_by=https://github.com/derio-net/super-fr/issues/2204 -->
### l-errors-r1-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2204] · resolves l-errors-r1: ops_profiles hides a failed profile read, so fr ops apply says it is not inside an ops profile

Filed at deliver as https://github.com/derio-net/super-fr/issues/2204.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved-2 created=2026-12-23T08:58:13+00:00 state=open resolves=l-security-r1 tracked_by=https://github.com/derio-net/super-fr/issues/2205 -->
### l-security-r1-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2205] · resolves l-security-r1: read_profiles prints dropped profile keys raw, so an unprotected fr-config can send terminal escape sequences

Filed at deliver as https://github.com/derio-net/super-fr/issues/2205.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved-2 created=2026-12-23T08:58:13+00:00 state=open resolves=l-security-r2 tracked_by=https://github.com/derio-net/super-fr/issues/2206 -->
### l-security-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2206] · resolves l-security-r2: Older refusals print a remote URL or git's stderr unredacted, so a token can reach a log

Filed at deliver as https://github.com/derio-net/super-fr/issues/2206.
