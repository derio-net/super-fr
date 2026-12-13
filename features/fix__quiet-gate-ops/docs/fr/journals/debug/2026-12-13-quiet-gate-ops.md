<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-quiet-gate-ops

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-12T23:47:53+00:00 -->
### repro · repro · Four DevOps gate bugs, all still present on main at 7c39161df

1983: apply_ops steps a checkless op with no apply as 'manual', so fr ops apply exits 1 and apply_phase stops with 'exited 1' before it reaches its attest hint. 1987: attest_op refuses every state but UNVERIFIABLE, while status folds an attestation from the PR head, the artifact pin or before a refresh as DONE (attested), which the gate does not count. 2002: 'seq 1 200000 | grep -q 5' and '| head -1' under bash -euo pipefail failed 20 of 20 times, 'grep -c' 0 of 20. 2003: the cut-over's ops branch holds two hand-made commits that drop the product's copies of .fr/ and the plan.

<!-- fr:journal kind=ruled-out scope=debug id=h-2013-solved-it created=2026-12-12T23:48:06+00:00 -->
### h-2013-solved-it · ruled-out · #2013 or #1996 already solved one of the four

2013 commits op records as they are written and rebases a dirty stage 3; 1996 accepts a byte-equal plan copy. Neither touches attest_op, the manual step, the op lints or the product side of refresh_artifact.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-12T23:48:19+00:00 -->
### root-cause · root-cause · Four separate causes

1983: the gate sends every open op through fr ops apply, an op with nothing to run included. 1987: attest_op has no re-record path; prove_op got one in #1988 (d-r2). 2002: probes run under pipefail and nothing reads the shape of a pipe; and the only check for the configuration setup is a one-line ruleset read in the op itself, because setup-config-app.sh has no read-only answer. 2003: after the move _refresh returns through refresh_artifact, which by design never moves the product ops branch, and stage 3's reset ran before the move.

<!-- fr:journal kind=finding scope=debug id=f-1983 created=2026-12-13T00:06:29+00:00 state=fixed -->
### f-1983 · finding [fixed] · The gate names what closes each open op (#1983)

apply_phase leaves an op with nothing to run (fr.ops.apply.by_hand) to the operator, skips only the ops that need it, and stops with the exact attest or prove command per op. Tests: test_ops_gate_review.py, the three after 'gh#1983'.

<!-- fr:journal kind=finding scope=debug id=f-1987 created=2026-12-13T00:06:40+00:00 state=fixed -->
### f-1987 · finding [fixed] · fr ops attest records again over its own closure (#1987)

attest_op takes the same confirmed re-record path as prove_op (_again). An op that has a check, or is closed another way, is still refused. Test: test_an_attested_op_can_be_attested_again_after_a_confirmation.

<!-- fr:journal kind=finding scope=debug id=f-2002 created=2026-12-13T00:06:52+00:00 state=fixed -->
### f-2002 · finding [fixed] · A check that breaks its own pipe is named, and the setup script answers for itself (#2002)

fr.ops.lint.early_reader and a self-review warning; scripts/setup-config-app.sh --check covers the ruleset, environment, secret and variable. Measured on BSD and GNU grep: -q, -m and head fail the pipe, 'grep x >/dev/null' and 'sed -n 1p' do not. Run live against derio-net/super-fr: set up, exit 0.

<!-- fr:journal kind=finding scope=debug id=f-2003 created=2026-12-13T00:07:03+00:00 state=fixed -->
### f-2003 · finding [fixed] · A workspace cut before the removal is reset to the default branch (#2003)

refresh_artifact is preceded by _leave_removed_artifacts: plan tracked at HEAD and gone from origin/<default> means reset, keeping uncommitted edits and refusing over an op's own product commits. Tests on a real git workspace: test_ops_refresh_quiet.py, after 'gh#2003'.
