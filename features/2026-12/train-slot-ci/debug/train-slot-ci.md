<!-- fr:journal-schema=6 -->
# Journal: 2026-12-train-slot-ci--train-slot-ci

<!-- fr:journal kind=repro scope=debug id=3262fe0e8ee1 created=2026-12-18T06:34:11+00:00 -->
### 3262fe0e8ee1 · repro · Queue slot 1 fails docs currency at the release tip

Run 50239455452, job 154948386486. In a private clone with origin/main at 8834d1ec215f and origin/fr-config fetched, detach 7808978a03fb and run fr docs check. Exit 1: components.md stale for nine paths (seven package manifests plus two plugin manifests). The single parent is a21c6dcf33ab.

<!-- fr:journal kind=repro scope=debug id=ed44358cafc4 created=2026-12-18T06:35:05+00:00 -->
### ed44358cafc4 · repro · Inherited push identity breaks synthetic CI after the workspace is cleared

GITHUB_ACTIONS=true CI=true GITHUB_REF=refs/heads/fr-queue/s-f7ea4061/slot-1 GITHUB_SHA=7808978a03fb4db1c74ec740c3b3fb9efcec579f GITHUB_EVENT_NAME=push GITHUB_WORKSPACE=$PWD GITHUB_EVENT_PATH=/tmp/event.json uv run pytest --fr-ended -m '' -q --no-cov tests/unit/test_ci_quiet_reads.py::test_each_ci_command_answers_as_in_a_workspace_with_no_worktree[2] tests/unit/test_ci_quiet_reads.py::test_a_push_event_or_another_checkouts_event_names_no_feature[push-event] tests/integration/test_scenarios.py::test_config_homes. All three red, including installed config-homes: missing GITHUB_WORKSPACE and inconsistent queue ref. All seven shards inspected; 50 failures confined to CI reads, placement, migration and 24 scenarios.

<!-- fr:journal kind=hypothesis scope=debug id=45298196619e created=2026-12-18T06:35:15+00:00 -->
### 45298196619e · hypothesis · Compare the complete pre-release slot; isolate synthetic event identity

The docs gate compares origin/main with HEAD, including the generated release. Only an exact replay of the release version change can justify checking its parent instead. CI fixtures re-enable CI after inheriting the real queue event, ref and SHA; the production refusal is correct.

<!-- fr:journal kind=repro scope=debug id=5984bd7e4a19 created=2026-12-18T06:38:23+00:00 -->
### 5984bd7e4a19 · repro · Real queue writer fails the unchanged tag judge

uv run pytest --fr-ended --no-cov tests/integration/test_train_slot_ci.py -k rebuilt: both red before the fix. On a private remote the real release program built an RC over a merge and a release-only final. The judge refused both: the tip was not made by github-actions[bot].

<!-- fr:journal kind=root-cause scope=debug id=d0eeca02b0f2 created=2026-12-18T06:38:33+00:00 -->
### d0eeca02b0f2 · root-cause · Generated version changes, inherited CI event, and lost release metadata

Docs checks HEAD, so a marked version-only tip is attributed to the slot. The autouse fixture strips the workspace but not the push event, ref or SHA, so synthetic CI reactivates a real slot identity. The driver deliberately recreates the release commit outside the sandbox with commit-tree, losing both bot identities. The trusted main program can opt into fixed metadata with one boolean; old programs keep their defaults.

<!-- fr:journal kind=finding scope=debug id=train-docs created=2026-12-18T06:42:53+00:00 state=fixed -->
### train-docs · finding [fixed] · Check the entire candidate combination before a proven release bump

The queue-only docs step validates the slot history, checks the release diff and matches generated version bytes before selecting the parent. The failed slot replay now checks eight changed paths against main. Ordinary PRs and the docs gate are unchanged.

<!-- fr:journal kind=finding scope=debug id=train-fixtures created=2026-12-18T06:42:53+00:00 state=fixed -->
### train-fixtures · finding [fixed] · Clear the inherited event and checkout together in pytest

The CI fixture drops the push name, ref, SHA and PR refs with the event file and workspace. Synthetic CI scenarios set their own context. No production identity check changed.

<!-- fr:journal kind=finding scope=debug id=train-writer created=2026-12-18T06:42:53+00:00 state=fixed -->
### train-writer · finding [fixed] · Preserve the bot author and committer on recreated releases

The trusted release program opts in with a strict boolean. Only the release commit-tree child gets the fixed bot metadata, including date retries. Old answers, ordinary combinations, the push identity and the tag judge are unchanged.

<!-- fr:journal kind=review scope=debug id=train-review created=2026-12-18T06:48:40+00:00 -->
### train-review · review · TrainSlotReview reviewed the docs proof, event isolation and release metadata

One in-scope finding on release ordering (d-r1), no out-of-scope findings.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-18T06:48:40+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Queue docs rejects valid version-only releases above the last final but below the parent RC.

With last final 4.23.0, a requested 4.23.1 is valid even when main carries 4.24.0-rc.1.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-18T06:48:40+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Queue docs rejects valid version-only releases above the last final but below the parent RC.

The release-only integration case now builds that exact sequence. The unchanged judge accepted it while the initial docs proof failed. Docs now proves a different, canonical version and exact generated delta; the release judge owns ordering against the last final.

<!-- fr:journal kind=finding scope=debug id=train-tree-proof created=2026-12-18T06:53:41+00:00 state=fixed -->
### train-tree-proof · finding [fixed] · Keep identical releases and reject even ignored gitlink edits

Independent review reproduced two more cases. Both new tests failed on 9ae08177da: a second untagged release of the same version was refused despite an identical tree and a passing judge; a changed gitlink hidden by .gitmodules ignore=all was stripped. ccebc9bff1 keeps a matching identical tip and checks NUL-delimited raw modes and the exact changed set with submodules visible before replay.
