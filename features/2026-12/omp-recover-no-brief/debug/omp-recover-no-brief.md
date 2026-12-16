<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-recover-no-brief--omp-recover-no-brief

<!-- fr:journal kind=repro scope=debug id=2cbace2e3977 created=2026-12-16T23:31:03+00:00 -->
### 2cbace2e3977 · repro · omp --recover under hc launches omp --restore with the HOLD brief; omp 19.7.0 refuses it

Walk (issue #2077): `fr triage batch replace hc-omp --recover --harness omp ...` fails at submission-uncertain; the new terminal shows `Error: --restore takes no prompt: the session goes on with its interrupted turn.` and sits at a shell. `omp --help` (19.7.0, read on this host): `--restore` resumes as --resume does, then goes on with what the last process left unfinished. Code: `hc_replacement.Recovery.prepare` sets `brief = omp.brief(target)`, which is the HOLD for a recovery_hold target; `Recovery.execute` builds `hc_session.launch_line(..., brief, resume=True)` -> `omp --restore <id> --model m -- "$p"`. Same shape in `Operation.prepare`/`_launch` (in-place) when the previous descriptor carries recovery_hold (a recovered omp replaced in place).

<!-- fr:journal kind=hypothesis scope=debug id=61af6aa19175 created=2026-12-16T23:31:26+00:00 -->
### 61af6aa19175 · hypothesis · the HOLD must be submitted after the restore takes input, as classic herdr recovery does

Classic `replacement.Operation._target_execution`: launch `--restore` with no brief, observe, target-ready, then `omp.wait_input` and submit the HOLD. hc's Recovery.execute and Operation._launch put it on the launch line instead. Tests in test_hc_replacement.py encode the bug (assert argv ends `--`, BRIEF for omp); the fake omp stub accepts any argv, unlike omp 19.7.0.

<!-- fr:journal kind=root-cause scope=debug id=87d7dd131d6c created=2026-12-16T23:34:19+00:00 -->
### 87d7dd131d6c · root-cause · hc omp restore paths put the HOLD on --restore's argv, which omp 19.7.0 refuses

Recovery.execute (launch_line with the brief, resume=True) and Operation._launch (brief_line for a recovery_hold omp) both launch `omp --restore <id> --model m -- "$p"`. omp exits with `--restore takes no prompt`, the shell returns, and wait_turn_started times out: submission-uncertain, --repair owed. Reproduced in test_hc_replacement.py once the fake omp refuses a prompt on --restore as omp 19.7.0 does (9 tests red with the walk's exact error).
