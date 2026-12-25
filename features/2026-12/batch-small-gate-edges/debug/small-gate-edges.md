<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-small-gate-edges--small-gate-edges

<!-- fr:journal kind=repro scope=debug id=repro-2231 created=2026-12-25T09:26:13+00:00 -->
### repro-2231 · repro · write to agent://Rev from a base clone is blocked as a file edit (#2231)

Through the omp extension's own tool_call handler, cwd an fr-enabled base clone: `write` to agent://Rev, proc://1/kill, local://x.md, cfg://a/b, file:///tmp/x and README.md are all blocked with the edit refusal.

<!-- fr:journal kind=repro scope=debug id=repro-2229 created=2026-12-25T09:26:41+00:00 -->
### repro-2229 · repro · Five removals after the log are missed in a directory holding ignored files (#2229)

Real git repo, .codegraph/ holding an ignored database, log written, then the removal, then newest_code_mtime: missed for reset --hard HEAD~, for rm plus commit --amend, for a staged-only file removed, for an assume-unchanged file unlinked, and for a sparse-checkout exclusion.

<!-- fr:journal kind=repro scope=debug id=repro-2233 created=2026-12-25T09:27:00+00:00 -->
### repro-2233 · repro · A dead connection on branch fix/unauthorized-retry reads as a refusal (#2233)

Checkout.push_leased to an unresolvable host: refs/heads/fix/x raises TransientPushError, refs/heads/fix/unauthorized-retry raises PushRefusedError. git's words are the same in both.
