<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-recover-no-brief--omp-recover-no-brief

<!-- fr:journal kind=repro scope=debug id=2cbace2e3977 created=2026-12-16T23:31:03+00:00 -->
### 2cbace2e3977 · repro · omp --recover under hc launches omp --restore with the HOLD brief; omp 19.7.0 refuses it

Walk (issue #2077): `fr triage batch replace hc-omp --recover --harness omp ...` fails at submission-uncertain; the new terminal shows `Error: --restore takes no prompt: the session goes on with its interrupted turn.` and sits at a shell. `omp --help` (19.7.0, read on this host): `--restore` resumes as --resume does, then goes on with what the last process left unfinished. Code: `hc_replacement.Recovery.prepare` sets `brief = omp.brief(target)`, which is the HOLD for a recovery_hold target; `Recovery.execute` builds `hc_session.launch_line(..., brief, resume=True)` -> `omp --restore <id> --model m -- "$p"`. Same shape in `Operation.prepare`/`_launch` (in-place) when the previous descriptor carries recovery_hold (a recovered omp replaced in place).
