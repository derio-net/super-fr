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
