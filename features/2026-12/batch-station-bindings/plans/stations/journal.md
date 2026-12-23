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
