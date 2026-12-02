# Shape of the change — release app hardening, round two

What was delivered (not what was planned), as a structure-diff of the code it touches.

```
packages/fr/src/fr/
├── triage/
│   ├── label_trust.py        + NEW  who added a trust label / wrote a marker, and may they?
│   │                                label_adder(events, label) -> newest labeled actor,
│   │                                  None when the newest event for it is `unlabeled`
│   │                                TrustReader(forge, repo)  one per repo per pass, cached
│   │                                label_trusted / marker_trusted -> Trusted
│   │                                  | Untrusted(login, permission) | Unread(reason)
│   │                                `[bot]` or empty login -> Untrusted, no permission read
│   ├── approval.py           ~  settle_approvals / settle_entry_approval / settle_release /
│   │                                settle_postmerge_done take `trust`; only a NEW record
│   │                                asks it (a live approval is never re-read)
│   │                                untrusted_label(trust, pr, label) -> reason | None
│   │                                _trusted_markers(..., writer) honours a write holder only
│   ├── operator_entries.py   ~  --preapproved judges fr's own login before it labels
│   ├── gitseam.py            ~  run_declared, Worktree.run          - REMOVED
│   │                                run_mirror ─┐
│   │                                run_contained ─┴─ _run_isolated(argv, cwd, timeout)
│   │                                  named env only, empty HOME, git-less export,
│   │                                  process group killed, timeout; a bad {placeholder}
│   │                                  is a GitError
│   ├── queue_exec.py         ~  _run_version(entry, block, abort): export -> run_contained
│   │                                -> copy back only version.files + lockfiles -> stage
│   │                                anything else, .git, a non-regular file, a failure or a
│   │                                timeout -> abort, VersionFailedError, hand the entry back
│   │                                rebase loop: relock BEFORE continue_pick (abort_pick)
│   └── model.py              ~  VersionBlock docstring: contained, not a sandbox
├── commands/triage_batch_cmd.py ~ _Driver.trust (reset each run_pass) into every settle,
│                                  and snapshot(): an untrusted First reads Unlabelled
├── ops/gate.py               ~  stage 2/4: an existing queue label is judged; an untrusted
│                                  one is removed and added again as fr
├── ghclient.py               ~  GhClient.label_events / repo_permission (+ projections)
├── real_ghclient.py          ~  both reads, paged
└── real_ghrestclient.py      ~  both reads; 404 on the permission read -> `none`

scripts/
├── release_guard.py          + NEW  ref == refs/heads/main, then the `release` environment:
│                                  custom branch policy only, no admin bypass, exactly
│                                  [main/branch]; any unread answer refuses
└── setup-release-app.sh      ~  prove_key: GET /app -> clear JWT -> consent (default no)
                                   -> fresh JWT -> mint

.github/workflows/release.yml ~
    guard (contents: read, actions: read, no env, no secret, 5 min)
      └─► prepare (environment: release) ─► collect/test ─► split-check ─► publish (release)
    the release environment is required in both token modes

tests/unit/test_tripwire_declared_commands.py + NEW  no declared command runs any other way
tests/unit/test_release_workflow.py          ~  every header claim -> one structural check
```
