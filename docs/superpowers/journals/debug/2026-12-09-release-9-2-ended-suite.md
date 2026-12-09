<!-- fr:journal-schema=5 -->
# Journal: 2026-12-09-release-9-2-ended-suite

<!-- fr:journal kind=repro scope=debug id=3acbdfac8673 created=2026-12-09T17:17:57+00:00 -->
### 3acbdfac8673 · repro · Release red at 9.2.0-rc.1 on every run since 2026-12-08 (7 runs); reproduced locally by pytest -m '' --fr-ended

Five minor fragments since v9.1.0 make the release compute 9.2.0, cut as -rc.1 while a gate waits; S1's transition ends at every 9.2 release, pre-releases included. Release run 48355605720: 26 failures over six shards (3 on 2026-12-08, growing with each merge). PR CI runs at 9.1.0 (transition open) and no CI job runs --fr-ended, so no PR saw it. Locally --fr-ended reproduces 17 of the 18 names the truncated release log shows.
