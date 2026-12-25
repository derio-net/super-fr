<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-small-gate-edges--small-gate-edges

<!-- fr:journal kind=repro scope=debug id=repro-2231 created=2026-12-25T09:26:13+00:00 -->
### repro-2231 · repro · write to agent://Rev from a base clone is blocked as a file edit (#2231)

Through the omp extension's own tool_call handler, cwd an fr-enabled base clone: `write` to agent://Rev, proc://1/kill, local://x.md, cfg://a/b, file:///tmp/x and README.md are all blocked with the edit refusal.
