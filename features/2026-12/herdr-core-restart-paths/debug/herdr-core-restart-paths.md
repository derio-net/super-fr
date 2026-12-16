<!-- fr:journal-schema=5 -->
# Journal: 2026-12-herdr-core-restart-paths--herdr-core-restart-paths

<!-- fr:journal kind=repro scope=debug id=repro-2073 created=2026-12-16T21:11:56+00:00 -->
### repro-2073 · repro · #2073: omp batch under a dotted checkout is skipped no-session-file

Walk 2026-12-16 (hc 0.1.23, omp 19.7.0): `fr-herdr restart-idle --host hc --discard-drafts` printed `skip no-session-file` for an omp batch whose checkout is `~/.cache/fr/walk/<fixture>`. omp filed its session at `~/.omp/agent/sessions/-.cache-fr-walk-<fixture>/<time>_<id>.jsonl`; `hc_session.omp_session_dir` looks in `--cache-fr-walk-<fixture>`. Same refusal in batch replace (hc_replacement inspect) and --recover (`_adopt_session`).
